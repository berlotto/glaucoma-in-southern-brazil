# BYM2 de pacientes em tratamento de glaucoma por macrorregião (plano 0010, tarefa 8).
# Especificação e regras de decisão: 00_planejamento/planos/0010/008_regras_decisao.md (commit f47dbf7, antes do ajuste).
# Uso (chamado por modelo_espacial.py): Rscript bym2.R <pasta_entrada> <pasta_saida>
suppressPackageStartupMessages(library(INLA))
args <- commandArgs(trailingOnly = TRUE)
ENT <- args[1]; SAI <- args[2]
SEMENTE <- 20261204L
NS <- 1000L
inla.setOption(num.threads = "1:1")
set.seed(SEMENTE)

pc_sd1 <- list(prec = list(prior = "pc.prec", param = c(1, 0.01)))
h_bym2 <- list(prec = list(prior = "pc.prec", param = c(1, 0.01)), phi = list(prior = "pc", param = c(0.5, 0.5)))

ler <- function(nome) {
  d <- read.csv(file.path(ENT, paste0(nome, ".csv")), encoding = "UTF-8")
  d$uf <- factor(d$uf, levels = c("RS", "PR", "SC"))
  d$ano_idx <- d$ano - 2015L
  d$area2 <- d$area
  N <- max(d$area); Tn <- max(d$ano_idx)
  d$k <- (d$ano_idx - 1L) * N + d$area          # índice da interação: área mais rápida
  d
}

estrutura_icar <- function(grafo) {
  g <- inla.read.graph(grafo)
  Q <- matrix(0, g$n, g$n)
  for (i in 1:g$n) { Q[i, g$nbs[[i]]] <- -1; Q[i, i] <- g$nnbs[i] }
  Q
}
estrutura_rw1 <- function(Tn) {
  D <- diff(diag(Tn)); t(D) %*% D
}

formula_base <- function(estado = TRUE, area = TRUE, grafo, kh = NULL, Rkh = NULL, Ckh = NULL, rd = 0) {
  f <- "y ~ 1"
  if (estado) f <- paste(f, "+ uf")
  if (area) f <- paste(f, "+ f(area, model = 'bym2', graph = grafo, scale.model = TRUE, constr = TRUE, hyper = h_bym2)")
  f <- paste(f, "+ f(ano_idx, model = 'rw2', scale.model = TRUE, constr = TRUE, hyper = pc_sd1)")
  if (!is.null(kh)) {
    if (kh == "I") f <- paste(f, "+ f(k, model = 'iid', hyper = pc_sd1)")
    else f <- paste(f, "+ f(k, model = 'generic0', Cmatrix = Rkh, rankdef = rd, constr = FALSE, extraconstr = Ckh, hyper = pc_sd1, diagonal = 1e-5)")
  }
  as.formula(f)
}

ajustar <- function(d, formula, familia = "nbinomial", grafo, Rkh = NULL, Ckh = NULL, rd = 0) {
  environment(formula) <- environment()
  tryCatch(
    inla(formula, family = familia, data = d, E = d$E,
         control.compute = list(waic = TRUE, dic = TRUE, cpo = TRUE, config = TRUE),
         control.predictor = list(compute = TRUE, link = 1),
         verbose = FALSE),
    error = function(e) { message("  erro: ", conditionMessage(e)); NULL })
}
# Nota: com E = ..., o INLA usa log(E) como offset (Poisson e binomial negativa), que é o offset da especificação.

criterios <- function(m) {
  if (is.null(m)) return(c(waic = NA, dic = NA, lcpo = NA, cpo_falhas = NA))
  c(waic = m$waic$waic, dic = m$dic$dic, lcpo = -mean(log(m$cpo$cpo), na.rm = TRUE), cpo_falhas = sum(m$cpo$failure > 0, na.rm = TRUE))
}

sigma_bym2 <- function(m) {
  mp <- m$marginals.hyperpar[["Precision for area"]]
  ms <- inla.tmarginal(function(x) 1 / sqrt(x), mp)
  c(sigma_mediana = inla.qmarginal(0.5, ms), sigma_q025 = inla.qmarginal(0.025, ms), sigma_q975 = inla.qmarginal(0.975, ms))
}

# log-risco por área (média dos anos em `anos`), por amostra da posterior
log_riscos <- function(m, d, amostras, anos = 1:10, kh = FALSE) {
  N <- max(d$area)
  nm <- rownames(amostras[[1]]$latent)
  pega <- function(prefixo) grep(paste0("^", prefixo, ":"), nm)
  i_int <- pega("\\(Intercept\\)"); i_pr <- pega("ufPR"); i_sc <- pega("ufSC")
  i_area <- pega("area")[1:N]; i_ano <- pega("ano_idx"); i_k <- if (kh) pega("k") else integer(0)
  uf_area <- tapply(as.character(d$uf), d$area, function(x) x[1])
  sapply(amostras, function(s) {
    x <- unname(s$latent[, 1])
    est <- c(RS = 0, PR = if (length(i_pr)) x[i_pr] else 0, SC = if (length(i_sc)) x[i_sc] else 0)
    l <- x[i_int] + unname(est[uf_area]) + x[i_area] + mean(x[i_ano][anos])
    names(l) <- names(uf_area)
    if (kh) { dl <- matrix(x[i_k], nrow = N); l <- l + rowMeans(dl[, anos, drop = FALSE]) }
    l
  })
}

fracao_estado <- function(L, uf_area) {
  apply(L, 2, function(l) {
    me <- ave(l, uf_area)
    v <- function(z) mean((z - mean(z))^2)
    v(me) / v(l)
  })
}

decidir <- function(nome, d, grafo, familia = "nbinomial", completo = FALSE) {
  message("== ", nome)
  m1 <- ajustar(d, formula_base(TRUE, TRUE, grafo), familia, grafo)
  m0 <- ajustar(d, formula_base(TRUE, FALSE, grafo), familia, grafo)
  if (is.null(m1) || is.null(m0)) return(list(linha = data.frame(modelo = nome, ajustado = FALSE)))
  s <- sigma_bym2(m1)
  amostras <- inla.posterior.sample(NS, m1, seed = SEMENTE, num.threads = "1:1")
  L <- log_riscos(m1, d, amostras)
  uf_area <- tapply(as.character(d$uf), d$area, function(x) x[1])
  fr <- fracao_estado(L, uf_area)
  h0 <- (s["sigma_q025"] > 0.05) && (m1$waic$waic < m0$waic$waic)
  p_rr <- rowMeans(L > 0)
  linha <- data.frame(modelo = nome, familia = familia, ajustado = TRUE, n_areas = max(d$area), n_obs = nrow(d),
                      t(s), waic_modelo = m1$waic$waic, waic_sem_area = m0$waic$waic,
                      h0_cond1_sigma_q025_maior_005 = unname(s["sigma_q025"] > 0.05),
                      h0_cond2_waic_menor = m1$waic$waic < m0$waic$waic, h0_rejeitada = unname(h0),
                      fracao_estado_mediana = median(fr), fracao_estado_q025 = quantile(fr, 0.025), fracao_estado_q975 = quantile(fr, 0.975),
                      p_fracao_menor_05 = mean(fr < 0.5), h1_sustentada = mean(fr < 0.5) > 0.95,
                      n_elevado = sum(p_rr > 0.95), n_reduzido = sum(p_rr < 0.05), row.names = NULL)
  rr <- data.frame(modelo = nome, area = as.integer(rownames(L)), nome = tapply(d$nome, d$area, function(x) x[1])[rownames(L)],
                   uf = uf_area[rownames(L)], rr_mediana = exp(apply(L, 1, median)), rr_q025 = exp(apply(L, 1, quantile, 0.025)),
                   rr_q975 = exp(apply(L, 1, quantile, 0.975)), p_rr_maior_1 = p_rr,
                   classificacao = ifelse(p_rr > 0.95, "registro elevado", ifelse(p_rr < 0.05, "registro reduzido", "sem diferença detectada")))
  list(linha = linha, rr = rr, m1 = m1, m0 = m0, amostras = amostras, L = L)
}

hiper <- function(m, nome) {
  h <- m$summary.hyperpar
  f <- m$summary.fixed
  rbind(data.frame(modelo = nome, parametro = rownames(h), media = h$mean, q025 = h$`0.025quant`, mediana = h$`0.5quant`, q975 = h$`0.975quant`),
        data.frame(modelo = nome, parametro = paste("fixo:", rownames(f)), media = f$mean, q025 = f$`0.025quant`, mediana = f$`0.5quant`, q975 = f$`0.975quant`))
}

# ------------------------------------------------------------------ principal + comparações
d <- ler("principal")
gm <- file.path(ENT, "macro.graph")
N <- max(d$area); Tn <- max(d$ano_idx)
P <- decidir("principal", d, gm, completo = TRUE)
linhas <- list(P$linha); rrs <- list(P$rr); hip <- list(hiper(P$m1, "principal"), hiper(P$m0, "principal sem efeito de área"))

comp <- list()
comp[["principal (estado + BYM2 + RW2)"]] <- criterios(P$m1)
comp[["sem efeito de área (estado + RW2)"]] <- criterios(P$m0)
m_semest <- ajustar(d, formula_base(FALSE, TRUE, gm), "nbinomial", gm)
comp[["sem efeito de estado (BYM2 + RW2)"]] <- criterios(m_semest)
if (!is.null(m_semest)) hip[[length(hip) + 1]] <- hiper(m_semest, "sem efeito de estado")

Rs <- estrutura_icar(gm); Rt <- estrutura_rw1(Tn)
kh <- list(
  I  = list(R = NULL, C = NULL, rd = 0),
  II = list(R = kronecker(Rt, diag(N)), C = kronecker(matrix(1, 1, Tn), diag(N)), rd = N),
  III = list(R = kronecker(diag(Tn), Rs), C = kronecker(diag(Tn), matrix(1, 1, N)), rd = Tn),
  IV = list(R = kronecker(Rt, Rs), C = rbind(kronecker(matrix(1, 1, Tn), diag(N)), kronecker(diag(Tn), matrix(1, 1, N))[-1, ]), rd = N + Tn - 1))
mkh <- list()
for (tp in names(kh)) {
  message("== Knorr-Held tipo ", tp)
  Ckh <- if (is.null(kh[[tp]]$C)) NULL else list(A = kh[[tp]]$C, e = rep(0, nrow(kh[[tp]]$C)))
  Rkh <- kh[[tp]]$R
  mkh[[tp]] <- ajustar(d, formula_base(TRUE, TRUE, gm, kh = tp, Rkh = Rkh, Ckh = Ckh, rd = kh[[tp]]$rd), "nbinomial", gm, Rkh, Ckh, kh[[tp]]$rd)
  comp[[paste0("interação Knorr-Held tipo ", tp)]] <- criterios(mkh[[tp]])
  if (!is.null(mkh[[tp]])) hip[[length(hip) + 1]] <- hiper(mkh[[tp]], paste("Knorr-Held", tp))
}
tc <- data.frame(modelo = names(comp), do.call(rbind, comp), row.names = NULL)
write.csv(tc, file.path(SAI, "comparacao_modelos.csv"), row.names = FALSE)
print(tc)

# se a interação vencer pelo WAIC, decomposição com o melhor modelo (2016–2025, 1º e último triênio)
cand <- tc[tc$modelo %in% c("principal (estado + BYM2 + RW2)", paste0("interação Knorr-Held tipo ", names(kh))) & !is.na(tc$waic), ]
melhor <- cand$modelo[which.min(cand$waic)]
inter <- list(melhor = melhor)
if (grepl("Knorr", melhor)) {
  tp <- sub(".*tipo ", "", melhor)
  am <- inla.posterior.sample(NS, mkh[[tp]], seed = SEMENTE, num.threads = "1:1")
  uf_area <- tapply(as.character(d$uf), d$area, function(x) x[1])
  for (jan in list(list("2016–2025", 1:10), list("2016–2018", 1:3), list("2023–2025", 8:10))) {
    L <- log_riscos(mkh[[tp]], d, am, anos = jan[[2]], kh = TRUE)
    fr <- fracao_estado(L, uf_area)
    inter[[jan[[1]]]] <- c(fracao_mediana = median(fr), q025 = unname(quantile(fr, 0.025)), q975 = unname(quantile(fr, 0.975)), p_menor_05 = mean(fr < 0.5))
  }
  ti <- data.frame(melhor = melhor, janela = names(inter)[-1], do.call(rbind, inter[-1]), row.names = NULL)
  write.csv(ti, file.path(SAI, "decomposicao_melhor_interacao.csv"), row.names = FALSE)
  print(ti)
}

# ------------------------------------------------------------------ diagnóstico do principal
m1 <- P$m1
sz <- grep("size for the nbinomial", names(m1$marginals.hyperpar), value = TRUE)
pred <- grep("^Predictor:", rownames(P$amostras[[1]]$latent))
yrep <- sapply(P$amostras, function(s) {
  eta <- s$latent[pred, 1]; mu <- d$E * exp(eta)
  rnbinom(length(mu), mu = mu, size = s$hyperpar[sz])
})
# (o Predictor do INLA não inclui log(E) quando E é passado como argumento; mu = E·exp(eta))
mu_hat <- m1$summary.fitted.values$mean * d$E
size_hat <- m1$summary.hyperpar[sz, "mean"]
pear <- (d$y - mu_hat) / sqrt(mu_hat + mu_hat^2 / size_hat)
diag_cel <- data.frame(area = d$area, nome = d$nome, ano = d$ano, y = d$y, E = d$E, mu_ajustado = mu_hat,
                       yrep_mediana = apply(yrep, 1, median), yrep_q025 = apply(yrep, 1, quantile, 0.025), yrep_q975 = apply(yrep, 1, quantile, 0.975),
                       p_preditivo = rowMeans(yrep <= d$y), pit = m1$cpo$pit, cpo = m1$cpo$cpo, cpo_falha = m1$cpo$failure, residuo_pearson = pear)
write.csv(diag_cel, file.path(SAI, "diagnostico_celulas.csv"), row.names = FALSE)
W <- as.matrix(read.csv(file.path(ENT, "macro_matriz.csv"), sep = ";", row.names = 1))
r_area <- tapply(pear, d$area, mean)
moran <- function(x, W) { z <- x - mean(x); n <- length(x); (n / sum(W)) * sum(W * outer(z, z)) / sum(z^2) }
I_obs <- moran(r_area, W)
set.seed(SEMENTE); I_perm <- replicate(999, moran(sample(r_area), W))
diag_res <- data.frame(
  medida = c("Moran I dos resíduos de Pearson médios por área", "p (permutação, 999, unilateral I ≥ observado)", "E[I] sob H0",
             "células com y fora do IC 95% preditivo", "células com p preditivo < 0,025 ou > 0,975", "células com falha de CPO",
             "PIT: p do teste de Kolmogorov-Smirnov contra uniforme", "LCPO"),
  valor = c(I_obs, (1 + sum(I_perm >= I_obs)) / 1000, -1 / (length(r_area) - 1),
            sum(d$y < diag_cel$yrep_q025 | d$y > diag_cel$yrep_q975), sum(diag_cel$p_preditivo < 0.025 | diag_cel$p_preditivo > 0.975),
            sum(m1$cpo$failure > 0, na.rm = TRUE), suppressWarnings(ks.test(m1$cpo$pit, "punif")$p.value), -mean(log(m1$cpo$cpo))))
write.csv(diag_res, file.path(SAI, "diagnostico_resumo.csv"), row.names = FALSE)
print(diag_res)

# ------------------------------------------------------------------ sensibilidades
sens <- list(
  list("s1 soma de pacientes-mês", "s1_pacientes_mes", "nbinomial", gm),
  list("s2a registros com H40.0", "s2a_registros_com_h400", "nbinomial", gm),
  list("s2b registros sem H40.0", "s2b_registros_sem_h400", "nbinomial", gm),
  list("s3 Poisson", "principal", "poisson", gm),
  list("s4a limite inferior do RS (3c)", "s4a_limite_inferior_rs", "nbinomial", gm),
  list("s4b sem consulta diagnóstica (3d)", "s4b_sem_consulta", "nbinomial", gm),
  list("região de saúde (69 áreas)", "regiao_saude", "nbinomial", file.path(ENT, "regiao.graph")))
for (s in sens) {
  ds <- ler(s[[2]])
  R <- decidir(s[[1]], ds, s[[4]], s[[3]])
  linhas[[length(linhas) + 1]] <- R$linha
  if (!is.null(R$rr)) rrs[[length(rrs) + 1]] <- R$rr
  if (!is.null(R$m1)) hip[[length(hip) + 1]] <- hiper(R$m1, s[[1]])
}
dec <- do.call(rbind, lapply(linhas, function(x) { for (c in setdiff(names(linhas[[1]]), names(x))) x[[c]] <- NA; x[names(linhas[[1]])] }))
write.csv(dec, file.path(SAI, "decisoes.csv"), row.names = FALSE)
write.csv(do.call(rbind, rrs), file.path(SAI, "rr_area.csv"), row.names = FALSE)
write.csv(do.call(rbind, hip), file.path(SAI, "hiperparametros.csv"), row.names = FALSE)
print(dec[, c("modelo", "sigma_q025", "waic_modelo", "waic_sem_area", "h0_rejeitada", "fracao_estado_mediana", "p_fracao_menor_05", "h1_sustentada", "n_elevado", "n_reduzido")])
writeLines(c(R.version.string, paste("INLA", as.character(packageVersion("INLA"))), paste("semente", SEMENTE), paste("amostras", NS),
             "int.strategy padrão (auto); num.threads = 1:1"), file.path(SAI, "versoes.txt"))
