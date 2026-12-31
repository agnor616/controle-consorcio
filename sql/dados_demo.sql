-- Dados de demonstração ampliados (12 cotas em 3 grupos) — cobre as 5 situações
-- e os limites 0, 1, 30, 31, 60 e 61 dias, além de parcelas futuras e já pagas.
-- Todas as datas são relativas a date('now','localtime') para a demonstração não envelhecer.

INSERT INTO cliente (id, nome, documento, telefone) VALUES
 (1,'Ana Teste','DOC-001','11 99999-0001'),
 (2,'Bruno Exemplo','DOC-002','11 99999-0002'),
 (3,'Carla Modelo','DOC-003','11 99999-0003'),
 (4,'Diego Simulacao','DOC-004',NULL),
 (5,'Elisa Amostra','DOC-005','11 99999-0005'),
 (6,'Fabio Cenario','DOC-006',NULL),
 (7,'Gabriela Teste','DOC-007','11 99999-0007'),
 (8,'Henrique Exemplo','DOC-008',NULL),
 (9,'Isabela Modelo','DOC-009','11 99999-0009'),
 (10,'Joao Simulacao','DOC-010',NULL),
 (11,'Larissa Amostra','DOC-011','11 99999-0011'),
 (12,'Marcos Cenario','DOC-012',NULL);

INSERT INTO grupo (id, codigo, bem) VALUES
 (1,'G100','Automovel'),
 (2,'G200','Imovel'),
 (3,'G300','Motocicleta');

INSERT INTO cota (id, cliente_id, grupo_id, numero, contemplada) VALUES
 (1,1,1,10,0),   -- EM_DIA: parcela paga e próxima ainda no futuro
 (2,2,1,11,0),   -- RECENTE (10 dias)
 (3,3,1,12,1),   -- JURIDICO (90 dias, contemplada, 2 parcelas)
 (4,4,2,5,0),    -- EM_DIA: vence HOJE (ainda não está atrasada)
 (5,5,2,6,0),    -- RECENTE: exatamente 1 dia
 (6,6,2,7,1),    -- RECENTE: exatamente 30 dias (contemplada só muda em >=61)
 (7,7,1,13,0),   -- NEGOCIAR: exatamente 31 dias
 (8,8,1,14,1),   -- NEGOCIAR: exatamente 60 dias (contemplada ainda negocia)
 (9,9,2,8,0),    -- EXCLUSAO: exatamente 61 dias, não contemplada (2 parcelas vencidas)
 (10,10,3,2,1),  -- JURIDICO: exatamente 61 dias, contemplada
 (11,11,3,3,0),  -- EXCLUSAO: 75 dias pela parcela vencida mais antiga
 (12,12,3,4,1);  -- JURIDICO: 125 dias, contemplada

INSERT INTO parcela (cota_id, numero, vencimento, valor_centavos, pago_em) VALUES
 (1,1,date('now','-20 days'),85000,date('now','-21 days')),
 (1,2,date('now','+10 days'),85000,NULL),

 (2,1,date('now','-10 days'),85000,NULL),
 (2,2,date('now','-40 days'),85000,date('now','-39 days')),

 (3,1,date('now','-90 days'),85000,NULL),
 (3,2,date('now','-60 days'),85000,NULL),

 (4,1,date('now','localtime'),120000,NULL),
 (4,2,date('now','+30 days'),120000,NULL),

 (5,1,date('now','-1 days'),120000,NULL),

 (6,1,date('now','-30 days'),120000,NULL),

 (7,1,date('now','-31 days'),85000,NULL),
 (7,2,date('now','+20 days'),85000,NULL),

 (8,1,date('now','-60 days'),85000,NULL),
 (8,2,date('now','-35 days'),85000,date('now','-34 days')),

 (9,1,date('now','-61 days'),120000,NULL),
 (9,2,date('now','-30 days'),120000,NULL),

 (10,1,date('now','-61 days'),50000,NULL),

 (11,1,date('now','-75 days'),50000,NULL),
 (11,2,date('now','-45 days'),50000,NULL),

 (12,1,date('now','-125 days'),50000,NULL);

INSERT INTO cobranca (cota_id, data, anotacao) VALUES
 (3, date('now','-12 days'), 'Ligação realizada: cliente pediu prazo para regularizar as 2 parcelas.'),
 (3, date('now','-4 days'), 'Segundo contato sem acordo. Caso sinalizado para avaliação jurídica (decisão humana).'),
 (7, date('now','-5 days'), 'Cliente informou que fará depósito na próxima sexta-feira.'),
 (9, date('now','-8 days'), 'Tentativa de contato por telefone; telefone não atendido.'),
 (9, date('now','-2 days'), 'Enviada carta de notificação de atraso; avaliar análise de exclusão.'),
 (11, date('now','-6 days'), 'Cota sem interação há mais de um mês; encaminhar para análise de exclusão.'),
 (12, date('now','-3 days'), 'Parecer preliminar registrado para revisão jurídica. O sistema apenas sinaliza.');
