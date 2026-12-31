-- Controle de Cobrança de Consórcio — schema SQLite
-- Autor: Ângelo Luiz da Silva
-- Valores em centavos (INTEGER). Datas em AAAA-MM-DD (TEXT ISO).
-- IMPORTANTE: PRAGMA foreign_keys é por conexão e não surte efeito dentro de transação.

PRAGMA foreign_keys = ON;

CREATE TABLE cliente (
  id INTEGER PRIMARY KEY,
  nome TEXT NOT NULL,
  documento TEXT NOT NULL UNIQUE,
  telefone TEXT
);

CREATE TABLE grupo (
  id INTEGER PRIMARY KEY,
  codigo TEXT NOT NULL UNIQUE,
  bem TEXT NOT NULL
);

CREATE TABLE cota (
  id INTEGER PRIMARY KEY,
  cliente_id INTEGER NOT NULL REFERENCES cliente(id),
  grupo_id INTEGER NOT NULL REFERENCES grupo(id),
  numero INTEGER NOT NULL,
  contemplada INTEGER NOT NULL DEFAULT 0 CHECK (contemplada IN (0,1)),
  UNIQUE (grupo_id, numero)
);

CREATE TABLE parcela (
  id INTEGER PRIMARY KEY,
  cota_id INTEGER NOT NULL REFERENCES cota(id),
  numero INTEGER NOT NULL,
  vencimento TEXT NOT NULL,
  valor_centavos INTEGER NOT NULL CHECK (valor_centavos > 0),
  pago_em TEXT,
  UNIQUE (cota_id, numero)
);

CREATE TABLE cobranca (
  id INTEGER PRIMARY KEY,
  cota_id INTEGER NOT NULL REFERENCES cota(id),
  data TEXT NOT NULL DEFAULT (date('now','localtime')),
  anotacao TEXT NOT NULL
);

CREATE TABLE config (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  limite_recente INTEGER NOT NULL CHECK (limite_recente >= 1),
  limite_negociar INTEGER NOT NULL CHECK (limite_negociar > limite_recente)
);
INSERT INTO config VALUES (1, 30, 60);

CREATE VIEW vw_atraso AS
SELECT c.id AS cota_id, cl.nome, g.codigo AS grupo, c.numero AS cota,
       c.contemplada,
       COUNT(p.id) AS parcelas_vencidas,
       COALESCE(SUM(p.valor_centavos), 0) AS total_centavos,
       COALESCE(CAST(julianday(date('now','localtime'))
                - julianday(MIN(p.vencimento)) AS INTEGER), 0) AS dias_atraso
FROM cota c
JOIN cliente cl ON cl.id = c.cliente_id
JOIN grupo g ON g.id = c.grupo_id
LEFT JOIN parcela p ON p.cota_id = c.id
     AND p.pago_em IS NULL
     AND p.vencimento < date('now','localtime')
GROUP BY c.id;

CREATE VIEW vw_situacao AS
SELECT a.*,
  CASE
    WHEN a.dias_atraso = 0 THEN 'EM_DIA'
    WHEN a.dias_atraso <= k.limite_recente THEN 'RECENTE'
    WHEN a.dias_atraso <= k.limite_negociar THEN 'NEGOCIAR'
    WHEN a.contemplada = 1 THEN 'JURIDICO'
    ELSE 'EXCLUSAO'
  END AS situacao
FROM vw_atraso a CROSS JOIN config k;

CREATE INDEX idx_parcela_cota_aberto ON parcela(cota_id, pago_em, vencimento);
CREATE INDEX idx_parcela_vencimento ON parcela(vencimento);
CREATE INDEX idx_cobranca_cota ON cobranca(cota_id);
CREATE INDEX idx_cota_cliente ON cota(cliente_id);
