# ANÁLISES POST HOC do BYM2 (plano 0013), pedidas pelo parecer estatístico (planos/0012/006). Não mudam a leitura principal
# (H0, H1 e classificação continuam pelas regras de planos/0010/008_regras_decisao.md).
# Especificação fixada antes do ajuste: planos/0013/000_especificacao.md (commit bbd98e6).
# Reutiliza as funções do bym2.R sem executá-lo: só as definições e constantes são avaliadas.
# Uso (chamado por modelo_espacial_posthoc.py): Rscript bym2_posthoc.R <pasta_entrada> <pasta_saida_posthoc> <bym2.R> <pop2022.csv> <rr_area_0010.csv>
suppressPackageStartupMessages(library(INLA))
args <- commandArgs(trailingOnly = TRUE)
ENT <- args[1]; SAI <- args[2]; BYM2 <- args[3]; POP <- args[4]; RR0010 <- args[5]

# ---- funções e constantes do bym2.R (sem rodar o resto do script)
QUERO <- c("SEMENTE", "NS", "pc_sd1", "h_bym2", "ler", "estrutura_icar", "estrutura_rw1", "formula_base", "ajustar",
           "criterios", "sigma_bym2", "log_riscos", "fracao_estado", "hiper")
for (e in parse(BYM2)) {
  if (is.call(e) && identical(e[[1]], as.name("<-")) && is.name(e[[2]]) && as.character(e[[2]]) %in% QUERO) eval(e, envir = globalenv())
}
stopifnot(all(sapply(QUERO, exists)))
inla.setOption(num.threads = "1:1")
set.seed(SEMENTE)
amostrar <- function(m) inla.posterior.sample(NS, m, seed = SEMENTE, num.threads = "1:1")
esc <- function(df, nome) { write.csv(df, file.path(SAI, nome), row.names = FALSE); message("  → ", nome) }
JAN <- list(`2016–2025` = 1:10, `2016–2018` = 1:3, `2019–2021` = 4:6, `2023–2025` = 8:10)

d <- ler("principal")
gm <- file.path(ENT, "macro.graph")
N <- max(d$area); Tn <- max(d$ano_idx)
uf_area <- tapply(as.character(d$uf), d$area, function(x) x[1])
nome_area <- tapply(d$nome, d$area, function(x) x[1])
Rs <- estrutura_icar(gm); Rt <- estrutura_rw1(Tn)
KH <- function(Tn, N, Rs) {
  Rt <- estrutura_rw1(Tn)
  list(II = list(R = kronecker(Rt, diag(N)), C = kronecker(matrix(1, 1, Tn), diag(N)), rd = N),
       IV = list(R = kronecker(Rt, Rs), C = rbind(kronecker(matrix(1, 1, Tn), diag(N)), kronecker(diag(Tn), matrix(1, 1, N))[-1, ]), rd = N + Tn - 1))
}
kh <- KH(Tn, N, Rs)
ajusta_kh <- function(dd, tp, familia = "nbinomial", escalar = FALSE, estado = TRUE, k = kh) {
  R <- k[[tp]]$R; C <- k[[tp]]$C
  if (escalar) R <- as.matrix(inla.scale.model(R, constr = list(A = C, e = rep(0, nrow(C)))))
  Ckh <- list(A = C, e = rep(0, nrow(C)))
  ajustar(dd, formula_base(estado, TRUE, gm, kh = tp, Rkh = R, Ckh = Ckh, rd = k[[tp]]$rd), familia, gm, R, Ckh, k[[tp]]$rd)
}

# ---- quantidades padrão (especificação, tarefa 2)
comp <- function(l, g) { m <- mean(l); me <- ave(l, g); c(entre = mean((me - m)^2), dentro = mean((l - me)^2), vt = mean((l - m)^2)) }
padrao <- function(rotulo, m, dd, am, kh_ = TRUE, janelas = JAN[c("2016–2025", "2016–2018", "2023–2025")]) {
  cr <- criterios(m)
  linha <- data.frame(analise = rotulo, waic = cr["waic"], dic = cr["dic"], lcpo = cr["lcpo"], cpo_falhas = cr["cpo_falhas"],
                      p_eff_waic = m$waic$p.eff, p_eff_dic = m$dic$p.eff, row.names = NULL)
  Lc <- NULL
  for (jn in names(janelas)) {
    L <- log_riscos(m, dd, am, anos = janelas[[jn]], kh = kh_)
    fr <- fracao_estado(L, uf_area[rownames(L)])
    tag <- gsub("–", "_", jn)
    linha[[paste0("fracao_", tag)]] <- median(fr)
    linha[[paste0("fracao_", tag, "_q025")]] <- unname(quantile(fr, 0.025))
    linha[[paste0("fracao_", tag, "_q975")]] <- unname(quantile(fr, 0.975))
    linha[[paste0("p_menor_05_", tag)]] <- mean(fr < 0.5)
    if (is.null(Lc)) Lc <- L
  }
  p <- rowMeans(Lc > 0)
  linha$n_elevado <- sum(p > 0.95); linha$n_reduzido <- sum(p < 0.05)
  list(linha = linha, L = Lc, p = p)
}

# ---- ajustes de referência (reajustados; a variação entre rodadas está em planos/0012/005)
message("== aditivo"); m_ad <- ajustar(d, formula_base(TRUE, TRUE, gm), "nbinomial", gm); am_ad <- amostrar(m_ad)
message("== KH IV"); m4 <- ajusta_kh(d, "IV"); am4 <- amostrar(m4)
message("== KH II"); m2 <- ajusta_kh(d, "II"); am2 <- amostrar(m2)
res <- list()
res[["aditivo (binomial negativa)"]] <- padrao("aditivo (binomial negativa)", m_ad, d, am_ad, FALSE)
res[["Knorr-Held IV (binomial negativa)"]] <- padrao("Knorr-Held IV (binomial negativa)", m4, d, am4)
res[["Knorr-Held II (binomial negativa)"]] <- padrao("Knorr-Held II (binomial negativa)", m2, d, am2)

# ================================================================== TAREFA 1
message("== tarefa 1")
ell_it <- function(s, kh_ = TRUE) {
  x <- unname(s$latent[, 1]); nm <- rownames(s$latent)
  pega <- function(p) grep(paste0("^", p, ":"), nm)
  est <- c(RS = 0, PR = if (length(pega("ufPR"))) x[pega("ufPR")] else 0, SC = if (length(pega("ufSC"))) x[pega("ufSC")] else 0)
  base <- x[pega("\\(Intercept\\)")] + unname(est[uf_area]) + x[pega("area")[1:N]]
  M <- matrix(base, N, Tn) + matrix(x[pega("ano_idx")], N, Tn, byrow = TRUE)
  if (kh_) M <- M + matrix(x[pega("k")], nrow = N)
  M
}
conf_t1 <- 0
linhas_ano <- list(); linhas_tri <- list()
amostras_ano <- array(NA, c(NS, Tn, 3)); amostras_tri <- list()
for (j in seq_len(NS)) {
  M <- ell_it(am4[[j]])
  for (t in 1:Tn) { cc <- comp(M[, t], uf_area); amostras_ano[j, t, ] <- cc; conf_t1 <- max(conf_t1, abs(cc[1] + cc[2] - cc[3]) / cc[3]) }
  for (jn in names(JAN)) {
    cc <- comp(rowMeans(M[, JAN[[jn]], drop = FALSE]), uf_area)
    amostras_tri[[jn]] <- rbind(amostras_tri[[jn]], cc)
    conf_t1 <- max(conf_t1, abs(cc[1] + cc[2] - cc[3]) / cc[3])
  }
}
resumo <- function(x) c(mediana = median(x), q025 = unname(quantile(x, 0.025)), q975 = unname(quantile(x, 0.975)))
for (t in 1:Tn) {
  a <- amostras_ano[, t, ]
  linhas_ano[[t]] <- data.frame(modelo = "Knorr-Held IV", ano = 2015 + t,
    t(c(sq_entre = resumo(a[, 1]), sq_dentro = resumo(a[, 2]), vt = resumo(a[, 3]), fracao = resumo(a[, 1] / a[, 3]))), check.names = FALSE)
}
esc(do.call(rbind, linhas_ano), "t1_variancia_ano.csv")
tri_kh <- lapply(names(JAN), function(jn) { a <- amostras_tri[[jn]]
  data.frame(modelo = "Knorr-Held IV", janela = jn, t(c(sq_entre = resumo(a[, 1]), sq_dentro = resumo(a[, 2]), vt = resumo(a[, 3]), fracao = resumo(a[, 1] / a[, 3]))), check.names = FALSE) })
# aditivo: por triênio (mesma definição)
tri_ad <- lapply(names(JAN), function(jn) {
  L <- log_riscos(m_ad, d, am_ad, anos = JAN[[jn]], kh = FALSE)
  a <- t(apply(L, 2, comp, g = uf_area[rownames(L)]))
  data.frame(modelo = "aditivo", janela = jn, t(c(sq_entre = resumo(a[, 1]), sq_dentro = resumo(a[, 2]), vt = resumo(a[, 3]), fracao = resumo(a[, 1] / a[, 3]))), check.names = FALSE) })
esc(rbind(do.call(rbind, tri_kh), do.call(rbind, tri_ad)), "t1_variancia_trienio.csv")
a1 <- amostras_tri[["2016–2018"]]; a3 <- amostras_tri[["2023–2025"]]
L1 <- log_riscos(m_ad, d, am_ad, anos = 1:3); L3 <- log_riscos(m_ad, d, am_ad, anos = 8:10)
ad1 <- t(apply(L1, 2, comp, g = uf_area[rownames(L1)])); ad3 <- t(apply(L3, 2, comp, g = uf_area[rownames(L3)]))
esc(data.frame(modelo = c("Knorr-Held IV", "Knorr-Held IV", "aditivo", "aditivo"), componente = c("sq_dentro", "sq_entre", "sq_dentro", "sq_entre"),
               p_2023_2025_maior_que_2016_2018 = c(mean(a3[, 2] > a1[, 2]), mean(a3[, 1] > a1[, 1]), mean(ad3[, 2] > ad1[, 2]), mean(ad3[, 1] > ad1[, 1])),
               razao_mediana = c(median(a3[, 2] / a1[, 2]), median(a3[, 1] / a1[, 1]), median(ad3[, 2] / ad1[, 2]), median(ad3[, 1] / ad1[, 1])),
               razao_q025 = c(quantile(a3[, 2] / a1[, 2], 0.025), quantile(a3[, 1] / a1[, 1], 0.025), quantile(ad3[, 2] / ad1[, 2], 0.025), quantile(ad3[, 1] / ad1[, 1], 0.025)),
               razao_q975 = c(quantile(a3[, 2] / a1[, 2], 0.975), quantile(a3[, 1] / a1[, 1], 0.975), quantile(ad3[, 2] / ad1[, 2], 0.975), quantile(ad3[, 1] / ad1[, 1], 0.975)),
               max_dif_abs_aditivo_entre_janelas = c(NA, NA, max(abs(ad3[, 2] - ad1[, 2])), max(abs(ad3[, 1] - ad1[, 1])))), "t1_comparacao_trienios.csv")
esc(data.frame(conferencia = "SQ_entre + SQ_dentro = VT em toda amostra, ano e triênio (erro relativo máximo)", valor = conf_t1, passou = conf_t1 <= 1e-10), "t1_conferencia.csv")
if (conf_t1 > 1e-10) stop("conferência da tarefa 1 falhou")
# tarefa 7: média de delta nos 10 anos, por área e amostra
dmax <- max(sapply(am4, function(s) { nm <- rownames(s$latent); x <- s$latent[grep("^k:", nm), 1]; max(abs(rowMeans(matrix(x, nrow = N)))) }))
dmax_ano <- max(sapply(am4, function(s) { nm <- rownames(s$latent); x <- s$latent[grep("^k:", nm), 1]; max(abs(colMeans(matrix(x, nrow = N)))) }))
esc(data.frame(quantidade = c("max |média de delta nos 10 anos| por área (todas as amostras)", "max |média de delta entre áreas| por ano"), valor = c(dmax, dmax_ano)), "t7_media_interacao.csv")

# ================================================================== TAREFA 2
message("== tarefa 2")
fronteira <- function(m, rotulo) {
  sz <- grep("size", names(m$marginals.hyperpar), value = TRUE)
  mg <- m$marginals.hyperpar[[sz]]
  # densidade de θ = log(tamanho) pela mudança de variável na grade do INLA (inla.tmarginal falha numericamente aqui)
  mg <- mg[mg[, 1] > 0 & is.finite(mg[, 2]), , drop = FALSE]
  th <- cbind(log(mg[, 1]), mg[, 2] * mg[, 1])
  dens <- th[, 2]
  th_mode <- m$mode$theta[grep("size", names(m$mode$theta))]
  data.frame(modelo = rotulo, mode_status = m$mode$mode.status, theta_modo = unname(th_mode), tamanho_modo = exp(unname(th_mode)),
             tamanho_mediana = inla.qmarginal(0.5, mg), tamanho_q025 = inla.qmarginal(0.025, mg), tamanho_q975 = inla.qmarginal(0.975, mg),
             densidade_borda_superior_rel = dens[length(dens)] / max(dens), theta_max_grade = max(th[, 1]),
             fronteira = (m$mode$mode.status != 0) || (dens[length(dens)] / max(dens) >= 0.01) || (unname(th_mode) > log(1e6)))
}
fr_tab <- rbind(fronteira(m2, "Knorr-Held II"), fronteira(m4, "Knorr-Held IV"), fronteira(m_ad, "aditivo (referência)"))
esc(fr_tab, "t2_fronteira.csv")
for (tp in c("II", "IV")) {
  message("  KH ", tp, " Poisson"); mp <- ajusta_kh(d, tp, "poisson"); res[[paste0("Knorr-Held ", tp, " (Poisson)")]] <- padrao(paste0("Knorr-Held ", tp, " (Poisson)"), mp, d, amostrar(mp))
  message("  KH ", tp, " escalado"); ms <- ajusta_kh(d, tp, escalar = TRUE); res[[paste0("Knorr-Held ", tp, " (priores escalados)")]] <- padrao(paste0("Knorr-Held ", tp, " (priores escalados)"), ms, d, amostrar(ms))
}

# ================================================================== TAREFA 3
message("== tarefa 3")
m_ad_se <- ajustar(d, formula_base(FALSE, TRUE, gm), "nbinomial", gm)
res[["aditivo sem efeito de estado"]] <- padrao("aditivo sem efeito de estado", m_ad_se, d, amostrar(m_ad_se), FALSE)
m4_se <- ajusta_kh(d, "IV", estado = FALSE)
res[["Knorr-Held IV sem efeito de estado"]] <- padrao("Knorr-Held IV sem efeito de estado", m4_se, d, amostrar(m4_se))
d_na <- d
impl <- (d$uf == "RS" & d$ano == 2016) | (d$nome == "SC · Serra Catarinense" & d$ano %in% 2016:2018)
stopifnot(sum(impl) == 10)
d_na$y[impl] <- NA
m4_na <- ajusta_kh(d_na, "IV")
res[["Knorr-Held IV sem os anos de implantação (NA)"]] <- padrao("Knorr-Held IV sem os anos de implantação (NA)", m4_na, d_na, amostrar(m4_na))
d8 <- d[d$ano >= 2018, ]; d8$ano_idx <- d8$ano - 2017L; d8$k <- (d8$ano_idx - 1L) * N + d8$area
Tn8 <- 8L; kh8 <- KH(Tn8, N, Rs)
m4_8 <- ajusta_kh(d8, "IV", k = kh8)
res[["Knorr-Held IV na janela 2018–2025"]] <- padrao("Knorr-Held IV na janela 2018–2025", m4_8, d8, amostrar(m4_8),
                                                      janelas = list(`2018–2025` = 1:8, `2023–2025` = 6:8))
ep_dif <- function(a, b) { x <- a$waic$local.waic - b$waic$local.waic; c(dif = sum(x), ep = sqrt(length(x) * var(x))) }
esc(data.frame(comparacao = c("Knorr-Held IV − Knorr-Held II", "Knorr-Held IV − aditivo"),
               rbind(ep_dif(m4, m2), ep_dif(m4, m_ad))), "t3_dif_waic.csv")

# ================================================================== TAREFA 4
message("== tarefa 4")
mrr <- function(m, rotulo) { s <- sigma_bym2(m); data.frame(modelo = rotulo, sigma_mediana = s[1], mrr_mediana = exp(0.954 * s[1]), mrr_q025 = exp(0.954 * s[2]), mrr_q975 = exp(0.954 * s[3]), row.names = NULL) }
esc(rbind(mrr(m_ad, "aditivo"), mrr(m4, "Knorr-Held IV")), "t4_mrr.csv")
fr1 <- function(l, g) { cc <- comp(l, g); cc[1] / cc[3] }
L4 <- res[["Knorr-Held IV (binomial negativa)"]]$L
lmed <- apply(L4, 1, median)
set.seed(SEMENTE); perm <- replicate(1000, fr1(lmed, sample(uf_area[names(lmed)])))
obs <- fr1(lmed, uf_area[names(lmed)])
dr <- ler("regiao_saude"); gr <- file.path(ENT, "regiao.graph")
m_r <- ajustar(dr, formula_base(TRUE, TRUE, gr), "nbinomial", gr)
Lr <- log_riscos(m_r, dr, amostrar(m_r))
uf_r <- tapply(as.character(dr$uf), dr$area, function(x) x[1])[rownames(Lr)]
lmr <- apply(Lr, 1, median)
set.seed(SEMENTE); perm_r <- replicate(1000, fr1(lmr, sample(uf_r)))
obs_r <- fr1(lmr, uf_r)
esc(data.frame(escala = c("macrorregião (Knorr-Held IV)", "região de saúde (aditivo, 69 áreas)"), n_areas = c(N, length(lmr)),
               fracao_observada_l_mediano = c(obs, obs_r), nulo_mediana = c(median(perm), median(perm_r)), nulo_q95 = c(quantile(perm, 0.95), quantile(perm_r, 0.95)),
               nulo_esperado_k1_n1 = c(2 / (N - 1), 2 / (length(lmr) - 1)), p_permutacao_maior_igual = c(mean(perm >= obs), mean(perm_r >= obs_r))), "t4_patamar_nulo.csv")
pop <- read.csv(POP); w <- pop$pop2022[match(as.integer(rownames(L4)), pop$area)]; w <- w / sum(w)
stopifnot(!any(is.na(w)))
frw <- apply(L4, 2, function(l) { g <- uf_area[rownames(L4)]; m <- sum(w * l); ms <- tapply(w * l, g, sum) / tapply(w, g, sum)
  sum(w * (ms[g] - m)^2) / sum(w * (l - m)^2) })
fr_ig <- fracao_estado(L4, uf_area[rownames(L4)])
esc(data.frame(ponderacao = c("pesos iguais (regra)", "população de 2022"), fracao_mediana = c(median(fr_ig), median(frw)),
               q025 = c(quantile(fr_ig, 0.025), quantile(frw, 0.025)), q975 = c(quantile(fr_ig, 0.975), quantile(frw, 0.975)),
               p_menor_05 = c(mean(fr_ig < 0.5), mean(frw < 0.5))), "t4_ponderacao.csv")

# ================================================================== TAREFA 5
message("== tarefa 5")
W <- as.matrix(read.csv(file.path(ENT, "macro_matriz.csv"), sep = ";", row.names = 1))
moran <- function(x, W) { z <- x - mean(x); n <- length(x); (n / sum(W)) * sum(W * outer(z, z)) / sum(z^2) }
diagn <- function(m, am, rotulo) {
  sz <- grep("size for the nbinomial", names(m$marginals.hyperpar), value = TRUE)
  pred <- grep("^Predictor:", rownames(am[[1]]$latent))
  set.seed(SEMENTE)
  yrep <- sapply(am, function(s) { mu <- d$E * exp(s$latent[pred, 1]); rnbinom(length(mu), mu = mu, size = s$hyperpar[sz]) })
  mu_hat <- m$summary.fitted.values$mean * d$E
  size_hat <- m$summary.hyperpar[sz, "mean"]
  pear <- (d$y - mu_hat) / sqrt(mu_hat + mu_hat^2 / size_hat)
  set.seed(SEMENTE); v <- runif(nrow(d))
  pit_a <- (m$cpo$pit - m$cpo$cpo) + v * m$cpo$cpo
  cel <- data.frame(modelo = rotulo, area = d$area, nome = d$nome, ano = d$ano, y = d$y, E = d$E, mu_ajustado = mu_hat,
                    yrep_q025 = apply(yrep, 1, quantile, 0.025), yrep_q975 = apply(yrep, 1, quantile, 0.975), p_preditivo = rowMeans(yrep <= d$y),
                    pit = m$cpo$pit, pit_aleatorizado = pit_a, cpo = m$cpo$cpo, cpo_falha = m$cpo$failure, residuo_pearson = pear)
  mor <- do.call(rbind, lapply(sort(unique(d$ano)), function(a) {
    r <- tapply(pear[d$ano == a], d$area[d$ano == a], mean)
    I <- moran(r, W); set.seed(SEMENTE); Ip <- replicate(999, moran(sample(r), W))
    data.frame(modelo = rotulo, ano = a, moran_I = I, p_unilateral = (1 + sum(Ip >= I)) / 1000) }))
  res_ <- data.frame(modelo = rotulo,
    medida = c("células com y fora do IC 95% preditivo", "células com falha de CPO", "LCPO", "PIT: KS p", "PIT aleatorizado: KS p",
               "anos com Moran p < 0,05", "tamanho da binomial negativa (média posterior)"),
    valor = c(sum(d$y < cel$yrep_q025 | d$y > cel$yrep_q975), sum(m$cpo$failure > 0, na.rm = TRUE), -mean(log(m$cpo$cpo)),
              suppressWarnings(ks.test(m$cpo$pit, "punif")$p.value), suppressWarnings(ks.test(pit_a, "punif")$p.value),
              sum(mor$p_unilateral < 0.05), size_hat))
  list(cel = cel, mor = mor, res = res_)
}
D_ad <- diagn(m_ad, am_ad, "aditivo"); D_4 <- diagn(m4, am4, "Knorr-Held IV")
esc(rbind(D_ad$cel, D_4$cel), "t5_diagnostico_celulas.csv")
esc(rbind(D_ad$mor, D_4$mor), "t5_moran_por_ano.csv")
esc(rbind(D_ad$res, D_4$res), "t5_diagnostico_resumo.csv")
cls <- function(p) ifelse(p > 0.95, "registro elevado", ifelse(p < 0.05, "registro reduzido", "sem diferença detectada"))
p4 <- res[["Knorr-Held IV (binomial negativa)"]]$p
r0 <- read.csv(RR0010, encoding = "UTF-8")
ad0 <- r0[r0$modelo == "principal", ]; ad0 <- ad0[match(as.integer(rownames(L4)), ad0$area), ]
sens <- r0[r0$modelo %in% c("s1 soma de pacientes-mês", "s2a registros com H40.0", "s2b registros sem H40.0", "s3 Poisson",
                             "s4a limite inferior do RS (3c)", "s4b sem consulta diagnóstica (3d)"), ]
todas <- function(a, classe) all(sens$classificacao[sens$area == a] == classe)
t5 <- data.frame(area = as.integer(rownames(L4)), nome = nome_area[rownames(L4)], uf = uf_area[rownames(L4)],
                 rr_aditivo = ad0$rr_mediana, rr_aditivo_q025 = ad0$rr_q025, rr_aditivo_q975 = ad0$rr_q975, p_aditivo = ad0$p_rr_maior_1, classe_aditivo = ad0$classificacao,
                 rr_kh4 = exp(apply(L4, 1, median)), rr_kh4_q025 = exp(apply(L4, 1, quantile, 0.025)), rr_kh4_q975 = exp(apply(L4, 1, quantile, 0.975)),
                 p_kh4 = p4, classe_kh4 = cls(p4), row.names = NULL)
t5$mesma_classe <- t5$classe_aditivo == t5$classe_kh4
t5$elevada_em_ambos_e_todas_sensibilidades <- t5$classe_aditivo == "registro elevado" & t5$classe_kh4 == "registro elevado" & sapply(t5$area, todas, classe = "registro elevado")
t5$reduzida_em_ambos_e_todas_sensibilidades <- t5$classe_aditivo == "registro reduzido" & t5$classe_kh4 == "registro reduzido" & sapply(t5$area, todas, classe = "registro reduzido")
esc(t5, "t5_classificacao.csv")

# ================================================================== tabela comum e hiperparâmetros
cols <- unique(unlist(lapply(res, function(r) names(r$linha))))
padr <- do.call(rbind, lapply(res, function(r) { x <- r$linha; for (c in setdiff(cols, names(x))) x[[c]] <- NA; x[cols] }))
esc(padr, "t2_t3_quantidades_padrao.csv")
writeLines(c("ANÁLISES POST HOC (plano 0013)", R.version.string, paste("INLA", as.character(packageVersion("INLA"))), paste("semente", SEMENTE), paste("amostras", NS),
             "int.strategy padrão (auto); num.threads = 1:1"), file.path(SAI, "versoes.txt"))
message("fim")
