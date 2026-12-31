-- Dados fictícios mínimos da especificação (3 cotas: Ana, Bruno e Carla).
-- Resultado esperado: Ana EM_DIA, Bruno NEGOCIAR, Carla JURIDICO.
-- As datas são relativas a hoje para o exemplo continuar correto em qualquer dia.

INSERT INTO cliente VALUES
 (1,'Ana Teste','DOC-001',NULL), (2,'Bruno Exemplo','DOC-002',NULL),
 (3,'Carla Modelo','DOC-003',NULL);
INSERT INTO grupo VALUES (1,'G100','Automovel');
INSERT INTO cota VALUES (1,1,1,10,0), (2,2,1,11,0), (3,3,1,12,1);
INSERT INTO parcela (cota_id,numero,vencimento,valor_centavos,pago_em) VALUES
 (1,1,date('now','-20 days'),85000,date('now','-21 days')),
 (2,1,date('now','-45 days'),85000,NULL),
 (3,1,date('now','-90 days'),85000,NULL),
 (3,2,date('now','-60 days'),85000,NULL);
