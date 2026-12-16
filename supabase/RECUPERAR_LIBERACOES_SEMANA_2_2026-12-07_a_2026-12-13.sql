-- S.I.N. Portal CAR — Recuperação controlada das liberações da Semana 2/2026
-- Fonte: snapshot fluxo_sequencial da execução ATIVA de Tiago em 16/12/2026.
-- Escopo: somente 07/12/2026 a 13/12/2026. Não altera outras semanas nem históricos legados.
-- Execute em Supabase SQL Editor usando Run normal (não é necessário habilitar RLS novamente).

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM public.portal_car_fluxo_controle
        WHERE id = 'principal'
          AND periodo_inicio = DATE '2026-12-07'
          AND periodo_fim = DATE '2026-12-13'
    ) THEN
        RAISE EXCEPTION 'Período global ativo não corresponde à Semana 2 (07/12/2026 a 13/12/2026). Nenhuma liberação foi alterada.';
    END IF;
END $$;

INSERT INTO public.portal_car_fluxo_etapas
    (periodo_inicio, periodo_fim, etapa, concluida, token, detalhe, usuario, atualizado_em)
VALUES
    (
        DATE '2026-12-07', DATE '2026-12-13', 'montar_dados', TRUE,
        '787eb96513fc76eb42c1817db557d060b8f1e9763c52314cab06d38c258d203f',
        'Montagem concluída sem IDs 800921 nem divergências pendentes. Estado recuperado da execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    ),
    (
        DATE '2026-12-07', DATE '2026-12-13', 'validacao_equals', TRUE,
        '6f07b1282ca77407fcc7c46034304e3208ee8ae3cc3b75030556fe031b2dd817',
        'Validação reprocessada; 2 divergências mantidas como justificadas, sem pendências em aberto. Liberação da etapa seguinte confirmada pelo operador, com ressalvas registradas para auditoria. Estado recuperado da execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    ),
    (
        DATE '2026-12-07', DATE '2026-12-13', 'validacao_baixa_automatica', TRUE,
        '6ec9d3191eab7a216c5676d88fd8f90b861beb7eb6d767f306f568aab2b7e035',
        'FBL5N conciliado em 100%, com autorização, data, bandeira, valor exato e parcelas; registros sem baixa permanecem Creditar. Estado recuperado da execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    ),
    (
        DATE '2026-12-07', DATE '2026-12-13', 'fb75', TRUE,
        'c16d672fce95b4a322919001ad26ce5c15df7c28d4fe8cfe36da34be9cbf21df',
        '230 vendas conciliadas exatamente no período 07/12/2026 a 13/12/2026. Estado de fluxo FB75 recuperado da execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    ),
    (
        DATE '2026-12-07', DATE '2026-12-13', 'validacao_sap', TRUE,
        '1a0dc5a5074c8cda9f428f6864f11f7d77d8cccffd27b30b4258211b4f6f4880',
        'Check das Baixas SAP Semana 2 — 07/12/2026 a 13/12/2026 concluído sem divergências. Estado recuperado da execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    ),
    (
        DATE '2026-12-07', DATE '2026-12-13', 'recalendarizacao', TRUE,
        '005c2738269f9b31ea483db493c580c09d78d1b4610a9e5df290768038c02693',
        'Conclusão confirmada pelo operador no módulo de recalendarização. Estado recuperado da execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    ),
    (
        DATE '2026-12-07', DATE '2026-12-13', 'validacao_sap_adq', FALSE,
        '56e5a8f1e742ac85a477d36c7beba8985432c794b90f265631f3ea4d25554901',
        '88 divergências identificadas. Mantida como não concluída conforme resultado registrado na execução ativa de 16/12/2026.',
        'tiago.nieva@sinimplantsystem.com', NOW()
    )
ON CONFLICT (periodo_inicio, periodo_fim, etapa)
DO UPDATE SET
    concluida = EXCLUDED.concluida,
    token = EXCLUDED.token,
    detalhe = EXCLUDED.detalhe,
    usuario = EXCLUDED.usuario,
    atualizado_em = NOW();

-- Conferência: deve retornar 7 etapas, sendo 6 concluídas e 1 não concluída.
SELECT
    periodo_inicio,
    periodo_fim,
    etapa,
    concluida,
    detalhe,
    usuario,
    atualizado_em
FROM public.portal_car_fluxo_etapas
WHERE periodo_inicio = DATE '2026-12-07'
  AND periodo_fim = DATE '2026-12-13'
ORDER BY CASE etapa
    WHEN 'montar_dados' THEN 1
    WHEN 'validacao_equals' THEN 2
    WHEN 'validacao_baixa_automatica' THEN 3
    WHEN 'fb75' THEN 4
    WHEN 'validacao_sap' THEN 5
    WHEN 'recalendarizacao' THEN 6
    WHEN 'validacao_sap_adq' THEN 7
    ELSE 99
END;
