# Histórico de Alterações do Projeto

## [2026-12-02] - Correção: Erro ao Cadastrar Ativo sem Número de Patrimônio (`code: "0000000000"`) e Feedback de Erro na UI
- **Descrição**: Investigação dos logs de produção (`solutis_manager_back/logs/2026-12-02.log`) e banco de dados identificou que o cadastro de ativos sem número de patrimônio (ex.: `HEADSET`, `typeId = '10'`) falhava com HTTP 400 (`Este Código já existe.`) porque o frontend aplicava `''.toString().padStart(10, '0')` gerando `code = "0000000000"`, colidindo com o ativo `#4594` previamente gravado com esse código. Além disso, o erro em formato de lista retornado pelo backend não era interpretado por `getErrorMessage`, exibindo apenas um toast genérico.
- **Arquivos Alterados / Adicionados**:
  - `solutis-agile-frontend/src/hooks/asset/useAssetDetail.ts`
  - `solutis-agile-frontend/src/hooks/asset/useAssetDetail.test.ts`
  - `solutis_manager_back/src/asset/service.py`
  - `solutis_manager_back/src/tests/test_asset_create.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  1. **Frontend (`useAssetDetail.ts`)**:
     - Extraída a função `buildAssetPayload`, que envia `registerNumber: null` e `code: null` quando `registerNumber` estiver vazio ou composto apenas por espaços, eliminando a geração indevida de `"0000000000"`.
     - Extraída a função `handleAssetMutationError` utilizando `normalizeApiErrors` (`@/lib/api-errors`), tratando arrays e objetos de erro da API, mapeando campos `snake_case` (como `register_number` → `registerNumber`), ignorando `setError` em campos ocultos (`code`, `general`) e exibindo toast amigável sem expor detalhes técnicos em erros HTTP 500+.
  2. **Backend (`solutis_manager_back/src/asset/service.py`)**:
     - Normalização defensiva em `AssetService.create_asset`: `code` e `register_number` em branco viram `None`, e `code == "0000000000"` sem `register_number` é normalizado para `None` (garantindo resiliência mesmo para clientes com cache antigo), mantendo a validação de unicidade para códigos legítimos.
  3. **Testes Automatizados (TDD)**:
     - Frontend: `useAssetDetail.test.ts` (8 testes passando) + checagem estática TypeScript (`tsc -b`).
     - Backend: `test_asset_create.py` (3 testes passando em SQLite in-memory).

## [2026-12-01] - Deploy Remoto: Módulo de Fornecedores, Relatório de Avaliação e Utilitários
- **Descrição**: Commit (`883b8a5`), push para a branch `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), sincronizando o repositório remoto (`git checkout main && git pull origin main`) e reconstruindo os containers dos serviços com versão incrementada via `./deploy.sh`.
- **Commit**: `883b8a5` (`feat: melhorias em fornecedores, relatorio de avaliacao e script de reconciliacao de ativos`)
- **Containers Atualizados no Host**:
  - `solutis-agile-frontend-prod` (`2.7.23` → `2.7.24`)
  - `solutis-procurement-prod` (`2.18.10` → `2.18.11`)
  - `solutis-report-prod` (`1.3.2` → `1.3.3`)
- **Containers Mantidos (sem alteração de versão)**: `solutis-taskview-prod` (`0.1.9`), `solutis-sync-prod` (`0.1.4`), `solutis-manager-back-prod` (`1.26.21`), `solutis-flow-back-prod` (`0.1.3`).
- **Status da Operação**: Sucesso total (exit code 0).

## [2026-11-30] - Regularização de Ativos Duplicados por Relançamento Patrimonial no TOTVS (Produção)
- **Descrição**: Unificação, na base de produção do Agile (servidor `Solutis`), dos ativos duplicados porque o TOTVS excluiu e relançou os tombos **4117 a 4130** com novos códigos (6764–6777 → 6778–6791). Para cada tombo, foi mantido o registro antigo (com comodatos/histórico), o código TOTVS dele foi atualizado para o novo, e foram removidos o registro duplicado sem vínculos e o código obsoleto em `assets_totvs`. Isso também evita que o job de remoção de órfãos (`delete_asset_totvs`) apague ativos com comodato.
- **Script** `.agents/scripts/reconcile_reloaded_assets.py` (reescrito):
  - Modos `--inspect`, `--dry-run`, `--execute`; detecção global `--all-duplicates`, `--tombos`, `--exclude-tombos`, `--json-report`.
  - `--execute` exige `--backup-json` (backup de `asset`, `asset_status_history` e `assets_totvs` antes de qualquer alteração).
  - Correspondência exata de tombo normalizado (sem `ilike`); checagem de todas as FKs de `asset.id` (comodato, manutenção, upgrade, baixa, avaliação técnica, histórico de status).
  - Ordem segura DELETE → flush → UPDATE para respeitar as constraints `UNIQUE` de `asset.code` e `assets_totvs.code`, em uma única transação.
  - Bloqueios automáticos: colisão de tombo Agile x TOTVS (registro fora de `assets_totvs`), números de série divergentes e múltiplos registros com vínculos.
  - Testes: `.agents/scripts/test_reconcile_reloaded_assets.py` (5 testes, SQLite em memória com FKs).
- **Resultado em produção**: 14 ativos atualizados, 14 duplicados removidos, 14 códigos obsoletos removidos de `assets_totvs`; 7 comodatos ativos preservados. Total de ativos: 4456 → 4442.
- **Backup**: `~/backups_agile/backup_assets_20261130_reconcile.json` no host Solutis.
- **Pendência (fora do escopo)**: o diagnóstico encontrou **322 tombos** em que um ativo cadastrado manualmente no Agile (tombo com 12 dígitos / sem código TOTVS) usa o mesmo número de um ativo diferente do TOTVS (ex.: tombo 3376 = micro-ondas no TOTVS x celular no Agile). Não são duplicados e precisam de decisão de negócio (renumeração).

## [2026-11-22] - Correções e Melhorias no Módulo de Fornecedores e Relatório de Avaliação
- **Descrição**: Atendimento completo às 5 solicitações do módulo de Fornecedores:
  1. **Persistência de Status de Fornecedor**: Correção no salvamento da situação/status do fornecedor (o payload de atualização agora transmite `situation` para o backend, `SupplierUpdateIn` suporta `situation_id` e o signal `verify_supplier_pendency` não sobrescreve mais status definidos manualmente para fornecedores existentes).
  2. **Erro ao Salvar Valor de Contrato (Domingues)**: Correção do helper `parseDecimalString` no frontend para suportar números diretamente do Mantine `<NumberInput>` sem disparar `val.trim is not a function`, e criação resiliente de registros relacionados (como `payment_details` e `contract`) quando ausentes no fornecedor pré-existente.
  3. **Anexos e Documentos Personalizados por Fornecedor**:
     - Suporte a inclusão de tipos de documentos específicos para um único fornecedor (`DomAttachmentType.supplier_id`), sem replicar para outros fornecedores do mesmo grau de risco.
     - Suporte a exclusão/dispensa de exigência de documentos por fornecedor através do novo modelo `SupplierExcludedAttachmentType`, evitando questionamentos em auditoria.
     - Fornecedores de produto (`DomSupplierType` contendo "PRODUTO") têm os anexos tratados como opcionais/completos sem bloquear o cadastro.
  4. **Campo de Observações em Dados Adicionais**: Adição do campo `notes` (`Observações`) no modelo `Supplier`, nos schemas e serializers do backend e no frontend na aba de Dados Adicionais com `<Textarea>`.
  5. **Relatório Consolidado de Avaliação por Quadrimestre**: Suporte a filtro por quadrimestre (`period_number`) e ano no microsserviço `solutis_report`, e adição de botão e modal de download na listagem de Fornecedores do frontend (`solutis-agile-frontend`), gerando a planilha Excel consolidada de todos os fornecedores (compatível com `Avaliação_Fornecedores_2026.3.xlsx`).
- **Arquivos Alterados / Adicionados**:
  - Backend (`solutis_procurement`):
    - `config/settings.py`
    - `src/supplier/models/domain.py`
    - `src/supplier/models/supplier.py`
    - `src/supplier/models/attachments.py`
    - `src/supplier/models/__init__.py`
    - `src/supplier/models/validators.py`
    - `src/supplier/migrations/0040_add_notes_custom_attachment_exclusions.py`
    - `src/api/v1/schemas/attachments.py`
    - `src/api/v1/schemas/suppliers.py`
    - `src/api/v1/controllers/suppliers.py`
    - `src/api/v1/routers/attachments.py`
    - `src/supplier/signals/supplier.py`
    - `src/supplier/tests/test_ninja_v1_api.py`
  - Relatórios (`solutis_report`):
    - `src/schemas/report.py`
    - `src/repositories/supplier_evaluation.py`
  - Frontend (`solutis-agile-frontend`):
    - `src/types/supplier-form.ts`
    - `src/lib/supplier-mappers.ts`
    - `src/api/generated/types/SupplierCreateIn.ts`
    - `src/api/generated/types/SupplierUpdateIn.ts`
    - `src/api/generated/types/SupplierOut.ts`
    - `src/services/api/supplier.ts`
    - `src/services/api/supplierEvaluationReport.ts`
    - `src/components/suppliers/form/additional-data-tab.tsx`
    - `src/components/suppliers/form/attachments-tab.tsx`
    - `src/routes/_dashboard/suppliers/index.tsx`
  - `.spec/changes-log.md`


## [2026-10-21] - Criação da Skill budget-estimator e Orçamento dos Formulários de Ativos e Fornecedores
- **Descrição**: Criação da skill de workspace `budget-estimator` (`.agents/skills/budget-estimator/`) contendo a metodologia e fórmulas de cálculo de horas e dias técnicos (média 4h/dia, 24h/semana, HP R$ 15,50), template HTML/CSS Paged Media (`budget_template.html`) e ferramenta CLI automatizada (`generate_budget_pdf.py` com Jinja2 e WeasyPrint) para geração de PDFs executivos One-Pager (1 página A4). Geração do orçamento técnico consolidado da implementação completa dos formulários de Ativos (FO-PAT-02) e Fornecedores/Compras (FO-AD-01).
- **Arquivos Adicionados / Alterados**:
  - `.agents/skills/budget-estimator/SKILL.md`
  - `.agents/skills/budget-estimator/templates/budget_template.html`
  - `.agents/skills/budget-estimator/scripts/generate_budget_pdf.py`
  - `Orcamento_Formularios_Ativos_Fornecedores.pdf`
  - `.spec/changes-log.md`

## [2026-10-13] - Deploy Remoto: Módulo de Compras e Sincronização de Fornecedores
- **Descrição**: Commit (`d71fa8f` e `f4285c6`), push para a branch `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), reconstruindo os containers dos serviços com versão incrementada, seguido da execução bem-sucedida do comando de sincronização de fornecedores via CSV.
- **Commits**: `d71fa8f` (`feat: melhorias no modulo de compras, bloqueio de traducao e atualizacao de fornecedores`) e `f4285c6` (`chore(deploy): adiciona parametro --post-cmd para execucao pos-deploy`)
- **Containers Atualizados no Host**:
  - `solutis-agile-frontend-prod` (`2.7.23`)
  - `solutis-procurement-prod` (`2.18.10`)
- **Sincronização Executada**:
  - Comando: `python manage.py sync_suppliers --from-csv-only` executado no contêiner `solutis-procurement-prod`.
  - Resultado: 45 fornecedores semeados e sincronizados com sucesso a partir do CSV (incluindo os 6 novos fornecedores adicionados).
- **Status da Operação**: Sucesso total (exit code 0), com sincronização via `git checkout main && git pull origin main`, `./deploy.sh` e execução remota pós-deploy.

## [2026-10-13] - Atualização da Base de Fornecedores via CSV e Comando sync_suppliers
- **Descrição**: Inclusão e atualização dos 6 fornecedores solicitados diretamente nos arquivos de dados CSV (`solutis_procurement/fornecedores.csv` e `solutis_procurement/data/fornecedores.csv`), suporte a sincronização via comando Django `python manage.py sync_suppliers` com opção `--from-csv-only` (offline/seed direto) e ampliação da suíte de testes unitários. Sem dependência de migration de dados.
- **Fornecedores Adicionados / Atualizados**:
  1. `DOMINGUES, CEARA & PIETROBON ADVOGADOS` | CNPJ: `67.542.036/0001-78` | Risco: `BAIXO`
  2. `WERTHEIMER SERVIÇOS DE SAÚDE MENTAL LTDA` | CNPJ: `53.172.704/0001-08` | Risco: `BAIXO`
  3. `MS TECH GROUP LTDA` | CNPJ: `65.343.385/0001-35` | Risco: `BAIXO`
  4. `COMPANHIA DE JESUS JESUITAS` | CNPJ: `33.544.362/0001-00` | Risco: `BAIXO`
  5. `ISABEL CRISTINA OSORIO DE OLIVA SERVICOS` | CNPJ: `59.531.496/0001-72` | Risco: `BAIXO`
  6. `ALGAR TELECOM S/A` | CNPJ: `71.208.516/0164-10` | Risco: `MÉDIO`
- **Arquivos afetados**:
  - `solutis_procurement/fornecedores.csv`
  - `solutis_procurement/data/fornecedores.csv`
  - `solutis_procurement/src/sync/services/supplier_sync.py`
  - `solutis_procurement/src/sync/management/commands/sync_suppliers.py`
  - `solutis_procurement/src/sync/tests/test_supplier_sync.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Arquivos CSV**: Atualizados com delimitador resiliente e nomes com vírgula entre aspas, totalizando 45 fornecedores com CNPJ válido e mapeamento de grau de risco (`BAIXO` e `MÉDIO`).
  - **Management Command (`sync_suppliers`)**: O comando `python manage.py sync_suppliers` agora aceita a flag `--from-csv-only` (ou `--offline`), permitindo carregar/semear a lista de fornecedores diretamente a partir do CSV em bancos locais ou ambientes sem conexão ativa ao TOTVS, além da sincronização padrão integrada ao TOTVS.
  - **Testes Unitários (TDD)**: Testes em `test_supplier_sync.py` atualizados para 7/7 casos cobrindo os 45 fornecedores, verificação individual dos 6 fornecedores solicitados e execução do comando `sync_suppliers` com `--from-csv-only`.

## [2026-10-13] - Melhorias e Correções no Módulo de Análise e Decisão de Compras
- **Descrição**: Atendimento às demandas de ajuste e novas funcionalidades no formulário e na listagem de Análise e Decisão de Compras: bloqueio de tradução indevida de nomes de fornecedores pelo navegador, suporte a múltiplos centros de custo, inclusão de campo de observação geral e filtro de período na listagem de processos.
- **Arquivos afetados**:
  - `solutis-agile-frontend/index.html`
  - `solutis-agile-frontend/src/styles/global.css`
  - `solutis-agile-frontend/src/types/PurchaseProcess.ts`
  - `solutis-agile-frontend/src/services/api/purchase-process.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessForm.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessList.ts`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-identification.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-suppliers-quote.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-items-detail.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-decision-approval.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-supplier-evaluation.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/process-table.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/print-view.tsx`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessFieldsAndFilters.test.ts`
  - `solutis_procurement/src/api/v1/schemas/purchase_process.py`
  - `solutis_procurement/src/api/v1/routers/purchase_process.py`
  - `solutis_procurement/src/supplier/tests/test_purchase_process.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  1. **Bloqueio de Tradução Indevida do Nome do Fornecedor**:
     - Configurado `index.html` com `lang="pt-BR"`, tag `<meta name="google" content="notranslate" />` e atributo `translate="no"` com classe `.notranslate` na raiz da aplicação.
     - Protegidos todos os campos de exibição, cotação, seleção de recomendação, tabela e visão de impressão dos nomes de fornecedores com `translate="no"`, `className="notranslate"` e `autoComplete="off"`, impedindo que navegadores traduzam termos empresariais (ex.: "Fast", "Total", "Solution").
  2. **Adição de Segundo Centro de Custo no Formulário**:
     - Atualizados schemas NinjaAPI (`centro_custo2`) e tipos frontend (`centroCusto2`).
     - Na aba de Identificação (`tab-identification.tsx`), implementada adição dinâmica de um segundo centro de custo através do botão "+ Adicionar outro centro de custo", com opção de exclusão.
     - Visão de impressão (`print-view.tsx`) atualizada para exibir ambos os centros de custo no cabeçalho quando preenchidos.
  3. **Campo de Observação Geral**:
     - Adicionado campo `observacao` ao schema de identificação no backend e na tipagem frontend.
     - Implementado campo de `Textarea` de observações gerais na aba de Identificação e exibição formatada na impressão.
  4. **Filtro por Período na Análise de Compras**:
     - Endpoint `list_purchase_processes` atualizado para aceitar parâmetros `periodo` (`mes`, `30`, `90`, `ano`), `data_inicio` e `data_fim`, com filtragem por `process_date` e fallback para `created_at__date`.
     - Frontend equipado com seletor de período dinâmico na barra de ferramentas da tabela (`process-table.tsx`) com opções pré-configuradas e seleção de intervalo de datas personalizado (data inicial e final).
  5. **Cobertura de Testes (TDD)**:
     - Backend: Criado teste unitário `test_purchase_process_cost_center_2_observation_and_period_filters` em `solutis_procurement`, 100% aprovado.
     - Frontend: Criada suíte de testes `usePurchaseProcessFieldsAndFilters.test.ts` cobrindo tipos, hooks de listagem e de formulário, 100% aprovada (16 testes de purchase-process).

## [2026-09-29] - Deploy Remoto: Correção da Tendência Mensal no Dashboard Executivo
- **Descrição**: Commit, push para a branch `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), reconstruindo os containers dos serviços com versão incrementada.
- **Commit**: `4a381bf` (`fix: correção da tendência mensal estática no dashboard executivo de compras`)
- **Containers Atualizados no Host**:
  - `solutis-agile-frontend-prod` (`2.7.22`)
  - `solutis-procurement-prod` (`2.18.9`)
- **Status da Operação**: Sucesso total (exit code 0), com sincronização via `git checkout main && git pull origin main` e execução do `./deploy.sh`.

## [2026-09-29] - Correção: Tendência Mensal Estática no Dashboard Executivo de Compras
- **Descrição**: Corrigido bug onde o gráfico "Tendência Mensal" no dashboard executivo exibia dados estáticos que não correspondiam aos valores reais dos processos de compras.
- **Causa Raiz (dupla)**:
  1. **Aritmética de meses incorreta**: usava `now - timedelta(days=i * 30)` para calcular os últimos 6 meses. Como meses têm 28-31 dias, a multiplicação por 30 podia pular ou repetir meses.
  2. **Filtro por `created_at` em vez de `process_date`**: a contagem era feita pela data de criação do registro no banco, não pela data efetiva do processo informada no formulário.
- **Solução Implementada**:
  - `solutis_procurement/src/api/v1/routers/purchase_process.py`:
    - Refatorada aritmética de meses para usar subtração direta de `now.month - i` com ajuste de ano (`while m <= 0: m += 12; y -= 1`).
    - Contagem mensal agora usa `process_date` como campo primário, com fallback para `created_at` quando `process_date` é nulo: `Q(process_date__year=y, process_date__month=m) | Q(process_date__isnull=True, created_at__year=y, created_at__month=m)`.
    - Filtro de período (30/90 dias, ano) também refatorado para usar `process_date` com fallback.

## [2026-09-29] - Correção: Exibição de Data com 1 Dia a Menos no Dashboard de Compras
- **Descrição**: Corrigido bug de fuso horário onde a coluna "Data" no dashboard e tabela de processos de compra (`process-table.tsx` e `print-view.tsx`) exibia a data com um dia a menos (ex.: dia 29/09 aparecia como 28/09).
- **Causa Raiz**: A função `formatDate` utilizava `new Date(iso).toLocaleDateString('pt-BR')`. Como o backend armazena datas no formato ISO `"YYYY-MM-DD"`, o construtor `new Date("YYYY-MM-DD")` interpreta a string em UTC à meia-noite (`00:00:00Z`). Em localidades com fuso horário negativo como o Brasil (GMT-3), a conversão para horário local recuava 3 horas para as 21:00 do dia anterior, diminuindo o dia em 1 unidade.
- **Solução Implementada**:
  - `src/hooks/purchase-process/usePurchaseProcessCalculations.ts`: Refatoradas as funções `formatDate` e `formatDateTime` para extrair diretamente os componentes de ano, mês e dia da string (`YYYY-MM-DD`) sem passar por conversão UTC do construtor `Date`.
  - `src/hooks/purchase-process/usePurchaseProcessForm.ts`: Inicialização de `identificacao.data` no formulário atualizada para utilizar `formatDateToLocalYMD(new Date())`, garantindo que novos processos criados no período noturno também usem a data local exata do usuário.
  - `src/hooks/purchase-process/usePurchaseProcessCalculations.test.ts`: Adicionada cobertura de testes automatizados garantindo que datas no formato `YYYY-MM-DD` nunca sofram recuo de dia (13 testes passando).

## [2026-09-29] - Deploy Remoto: Formulários de Ativos (FO-PAT-02) e Compras (FO-AD-01)
- **Descrição**: Commit, push para a branch `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), reconstruindo e reiniciando os containers dos serviços com versão incrementada (`solutis-agile-frontend-prod` v2.7.21, `solutis-manager-back-prod` v1.26.21 e `solutis-procurement-prod` v2.18.8).
- **Commit**: `842f032` (`feat: melhorias e correções nos formulários de compras e ativos`)
- **Containers Atualizados no Host**:
  - `solutis-agile-frontend-prod` (`2.7.21`)
  - `solutis-manager-back-prod` (`1.26.21`)
  - `solutis-procurement-prod` (`2.18.8`)
- **Status da Operação**: Sucesso total (exit code 0), com sincronização via `git checkout main && git pull origin main` e execução do `./deploy.sh`.

## [2026-09-29] - Correções e Melhorias dos Formulários de Ativos (FO-PAT-02) e Compras (FO-AD-01)
- **Descrição**: Atendimento completo aos apontamentos levantados nos testes dos formulários de Avaliação Técnica e Descarte de Ativos (FO-PAT-02) e Análise e Decisão de Compras (FO-AD-01) decorrentes das reuniões de 24/09 e 25/09/2026.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-suppliers-quote.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-items-detail.tsx`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessCurrencyParsing.test.ts`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/identification-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/esg-weight-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/compliance-attachments-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/evaluation-form.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `solutis_manager_back/.pre-commit-config.yaml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  1. **Máscara e Parsing Numérico em Compras (A-14 / N-09)**:
     - Criada a função unificada `parseCurrencyOrNull` em `tab-suppliers-quote.tsx` e `tab-items-detail.tsx`, tratando com robustez a distinção entre vírgula brasileira (`12,50`), ponto decimal do teclado numérico numpad (`12.50`) e separadores de milhar (`1.250,50`).
     - Removido o prefixo visual estático `prefix="R$ "` dos inputs de cotação que causava duplicidade visual e bugs de posicionamento do cursor.
     - Cobertura de testes unitários com 100% de sucesso em `usePurchaseProcessCurrencyParsing.test.ts`.
  2. **Busca Estrita e Priorizada por Tombo (A-02 / N-02)**:
     - Refatorado `find_asset_by_identifier` em `solutis_manager_back/src/asset_evaluation/service.py` eliminando busca frouxa via `ilike("%{q}%")`.
     - Implementada busca com três níveis: correspondência exata, correspondência com normalização de zeros (`stripped`, `zfill(6)`, `zfill(8)`, `zfill(10)`) e correspondência por prefixo (`q%`) ordenada pelo tamanho da string, evitando trazer tombos semelhantes com números no meio da string.
     - Teste de integração backend em `test_asset_evaluation.py` aprovado com sucesso.
  3. **Tombo Opcional para Bem Não Tombado (N-03)**:
     - Validação dinâmica em `identification-section.tsx` utilizando a função `validate` no React Hook Form, exigindo descrição detalhada apenas se `is_unregistered` for verdadeiro e exigindo tombo apenas se for falso.
     - Limpeza automática de erros com `clearErrors` ao alternar o switch, destravando a submissão do formulário.
  4. **Matriz de Componentes e Feedback de Envio (A-05 / N-04)**:
     - Função `clearAllComponents` em `useAssetEvaluationForm.ts` atualizada para invocar `remove()` do `useFieldArray`, sincronizando o estado visual e a lista de campos.
     - Adicionado callback de erro `onFormError` no `handleSubmit` emitindo notificação toast alertando caso algum campo obrigatório não tenha sido preenchido antes do envio.
  5. **Remoção Correta de Evidências e Anexos (A-10 / N-07)**:
     - `removePendingUpload` ajustado para receber e remover por referência do objeto alvo `{ file, checklistKey }` em vez de depender de índice numérico relativo da lista filtrada.
  6. **Ajustes ESG e Manifesto MTR (A-07 / A-08)**:
     - Removida lista de parceiros ESG fictícios de teste em `esg-weight-section.tsx`.
     - Campo `waste_manifest` atualizado com o rótulo "Nº Manifesto de Transporte de Resíduos (MTR)" e placeholder instrutivo.
     - Inclusão do item correspondente no checklist de conformidade (`compliance-attachments-section.tsx`) exibindo badge azul dinâmico com o número MTR informado.
  7. **Persistência de Avaliador/Localização e Feedback Contábil (A-03 / A-04 / A-09)**:
     - `evaluator_name` e `current_location` convertidos para campos controlados (`Controller`) com fallback para string vazia, eliminando conflito com `register`.
     - `handleApplyFormula` em `financial-section.tsx` atualizado para exibir notificação toast com o resumo do cálculo (VCL, depreciação acumulada e meses) fornecendo feedback visual imediato ao usuário.
  8. **Qualidade de Código e Pre-commit (Regra 4)**:
     - Padronizado `.pre-commit-config.yaml` em `solutis_manager_back` com `ruff` (`--fix`) e `ruff-format`.
  9. **Validação e Testes**:
     - Suíte do backend (`pytest`): 23 testes passando em 16.36s.
     - Suíte do frontend (`vitest`): 100% dos testes passando.
     - Checagem estática TypeScript (`tsc -b`): 0 erros.

## [2026-09-29] - Inclusão do Tópico 5 (Conformidade & Evidências) no Formulário de Compra (FO-AD-01)
- **Descrição**: Adicionado novo tópico "5. Conformidade & Evidências" no formulário de Análise e Decisão de Compras (FO-AD-01) e reordenado o tópico anterior para "6. Avaliação do Fornecedor". As informações e anexos comprobatórios (Comprovação de Solicitação, Comprovação de Autorização da Compra, Nota Fiscal e Cotações) são persistidos no banco de dados e recuperados para visualização e edição posterior, com inicialização vazia para formulários já preenchidos.
- **Arquivos afetados**:
  - `solutis_procurement/src/supplier/models/purchase_process.py`
  - `solutis_procurement/src/supplier/migrations/0039_suppliertotvs_suppliertypetotvs_and_more.py`
  - `solutis_procurement/src/api/v1/schemas/purchase_process.py`
  - `solutis_procurement/src/api/v1/routers/purchase_process.py`
  - `solutis_procurement/src/supplier/tests/test_purchase_process.py`
  - `solutis-agile-frontend/src/types/PurchaseProcess.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessForm.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessCompliance.test.ts`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-compliance-evidence.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/process-form.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/print-view.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  1. **Persistência no Banco de Dados**: Adicionado campo `compliance = models.JSONField(default=dict, blank=True)` na entidade `PurchaseProcess` no Django, com migration correspondente.
  2. **Contratos de API e Endpoints**:
     - `PurchaseProcessCreateIn`, `PurchaseProcessUpdateIn` e `PurchaseProcessOut` atualizados com schemas tipados para `conformidade` (`comprovacaoSolicitacao`, `autorizacaoCompra`, `notaFiscal`, `cotacoes`, e lista de arquivos com metadados e URL).
     - Endpoints `POST /api/v1/purchase-processes/` e `PUT /api/v1/purchase-processes/{id}/` ajustados para persistir e atualizar os dados e arquivos de conformidade.
     - `GET /api/v1/purchase-processes/{id}/` serializa `conformidade` garantindo retrocompatibilidade (retorna `{}` quando nulo).
  3. **Interface do Usuário (Frontend)**:
     - Novo componente `TabComplianceEvidence` renderiza os 4 cartões com checkbox interativo, seletor de arquivos (`FileButton` aceitando PDF e imagens), contador dinâmico de anexos no badge superior, listagem de arquivos anexados com visualização/download e exclusão.
     - `ProcessForm` atualizado com o fluxo de abas: `1. Identificação`, `2. Cotação de Fornecedores`, `3. Detalhamento dos Itens`, `4. Decisão & Aprovação`, `5. Conformidade & Evidências` e `6. Avaliação do Fornecedor`.
     - `usePurchaseProcessForm` inicializa `conformidade` com valores vazios caso o registro já existisse sem este campo, permitindo o preenchimento fluido em processos anteriores ou novos.
     - `print-view.tsx` atualizado com o tópico 5 impresso e avaliação no tópico 6.
  4. **Testes Automatizados (TDD)**:
     - Teste de integração backend em `test_purchase_process.py` validando criação, persistência, alteração e retrocompatibilidade com formulários legados (144 testes passando no backend).
     - Testes unitários frontend em `usePurchaseProcessCompliance.test.ts` validando inicialização vazia, payload de envio e compatibilidade (8 testes passando no frontend, 100% typecheck e lint limpos).

## [2026-09-28] - Deploy Remoto: Correção de Checklist e Imagens no Comodato
- **Descrição**: Commit, push para a branch `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), reconstruindo e reiniciando os containers dos serviços com versão incrementada (`solutis-agile-frontend-prod` v2.7.20 e `solutis-manager-back-prod` v1.26.20).
- **Commit**: `0c0997d` (`fix: anexar imagens e checklist de verificacao no comodato`)
- **Containers Atualizados no Host**:
  - `solutis-agile-frontend-prod` (`2.7.20`)
  - `solutis-manager-back-prod` (`1.26.20`)
- **Status da Operação**: Sucesso total (exit code 0), com sincronização via `git checkout main && git pull origin main` e execução do `./deploy.sh`.

## [2026-09-28] - Correção: Inclusão de Imagens e Checklist de Verificação no Comodato
- **Descrição**: Investigação de logs do período de 21 a 25/09/2026 e correção do problema reportado onde imagens de verificação e o checklist de verificação não constavam nos contratos de comodato e documentos gerados.
- **Arquivos afetados**:
  - `solutis_manager_back/src/lending/controllers/lending.py`
  - `solutis_manager_back/src/lending/services/attachments.py`
  - `solutis_manager_back/src/document/schemas.py`
  - `solutis_manager_back/src/document/service.py`
  - `solutis_manager_back/src/utils.py`
  - `solutis_manager_back/templates/comodato_pj.html`
  - `solutis_manager_back/templates/verification.html`
  - `solutis_manager_back/src/lending/tests/test_controller.py`
  - `solutis_manager_back/src/lending/tests/test_document_service.py`
  - `solutis-agile-frontend/src/hooks/lending/useLendingVerification.ts`
  - `solutis-agile-frontend/src/hooks/lending/useContractLendingDetail.ts`
  - `solutis-agile-frontend/src/hooks/lending/useLendingVerification.test.ts`
  - `.spec/changes-log.md`
- **Causa Raiz & Soluções Implementadas**:
  1. **Ordem de Execução no Backend (`create_lending_flow`)**: A chamada a `document_service.create_contract(...)` ocorria antes de `verification_service.create_answer_verification(...)`. Como `create_contract` busca as respostas no banco de dados, a consulta retornava vazia (`[]`), omitindo o bloco "VERIFICAÇÃO DO ATIVO" do PDF do contrato gerado. Ajustada a ordem para persistir as respostas na sessão antes da geração do contrato.
  2. **Template PJ sem Bloco de Verificação**: O template `templates/comodato_pj.html` não continha o bloco `{% if verifications %}` nem o CSS correspondente (ao contrário do `comodato.html`). Adicionados os estilos e a seção de verificação no template PJ.
  3. **Visualização de Verificação sem Anexos**: `get_verification_document` e `templates/verification.html` geravam apenas as perguntas e respostas, sem incluir as imagens anexadas do checklist. Adicionado o repasse de `attachments_files` e renderização dos anexos fotográficos no PDF de verificação.
  4. **Leitura Segura de Anexos**: Em `LendingAttachmentService.upload_attachment`, adicionado rewind (`seek(0)`) e leitura assíncrona segura (`await read()` / fallback `file.read()`) do payload de arquivo recebido.
  5. **Resets Involuntários e Validação de Imagens no Frontend**:
     - No hook `useLendingVerification.ts`, `addVerificationImages` agora possui fallback por extensão de arquivo caso o MIME type venha em branco ou genérico.
     - A transição inicial de `assetType` (de vazio para tipo de ativo) agora é protegida para não disparar `resetVerificationFlow()`.
     - No modal de confirmação de envio (`useContractLendingDetail.ts`), ao clicar em "Cancelar e verificar informações", a chamada indevida a `resetVerificationFlow()` foi removida, garantindo que o usuário não perca as fotos e respostas já preenchidas ao revisar os dados gerais.
  6. **Testes Automatizados**: Criados e atualizados testes unitários e de integração no backend (`test_controller.py`, `test_document_service.py`) e frontend (`useLendingVerification.test.ts`), todos aprovados (35 testes backend, 100% typecheck frontend).

## [2026-09-24] - Deploy Remoto: Correções em Formulários e Cálculo Automático do VCL
- **Descrição**: Commit, push para a branch `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), reconstruindo e reiniciando os containers dos serviços que tiveram versão incrementada (`solutis-agile-frontend-prod` v2.7.19, `solutis-manager-back-prod` v1.26.19 e `solutis-procurement-prod` v2.18.7).
- **Commit**: `a662ac3` (`feat: correcoes nos formularios FO-PAT-02 e FO-AD-01 e calculo contabil automatico do VCL`)
- **Containers Atualizados no Host**:
  - `solutis-agile-frontend-prod` (`2.7.19`)
  - `solutis-manager-back-prod` (`1.26.19`)
  - `solutis-procurement-prod` (`2.18.7`)
- **Status da Operação**: Sucesso total (exit code 0), com sincronização via `git pull origin main` e execução do `./deploy.sh`.

## [2026-09-24] - Implementação do Cálculo Automático do Valor Contábil Líquido (VCL)
- **Descrição**: Implementação completa da "Especificação – Cálculo automático do valor contábil líquido" (24/09/2026 · Beatriz Cunha) para o módulo de Avaliação Técnica de Patrimônio (FO-PAT-02). O sistema calcula linearmente a depreciação mensal e acumulada, meses decorridos e valor contábil líquido de cada bem a partir de categorias fiscais dinâmicas (IN RFB 1.700/2017), valor residual, data de referência customizável e data de baixa.
- **Arquivos afetados**:
  - `solutis_manager_back/src/asset_evaluation/vcl.py`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/alembic/versions/2026-09-24_220000_add_asset_depreciation_category_and_vcl_fields.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/src/asset_evaluation/router.py`
  - `solutis_manager_back/src/tests/test_vcl_calculation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `solutis-agile-frontend/src/lib/utils.ts`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis-agile-frontend/src/services/api/asset-evaluation.ts`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `.spec/changes-log.md`
- **Impacto / Regras implementadas**:
  1. **Regra de Cálculo Linear Mensal**: Mês de aquisição conta como mês cheio (`(ano_ref - ano_aq)*12 + (mes_ref - mes_aq) + 1`). Vida útil em meses calculada por `100 ÷ taxa anual × 12`. Depreciação mensal `base_depreciavel ÷ vida_util` com arredondamento em 2 casas decimais.
  2. **Ajuste de Centavos no Último Mês**: No último mês de depreciação (ou superior), a depreciação acumulada é igualada exatamente à base depreciável (`acumulada = base`), absorvendo eventuais centavos de arredondamento.
  3. **Piso do Valor Residual**: O Valor Contábil Líquido nunca fica inferior ao valor residual (`VCL >= residual_value`).
  4. **Parada na Baixa**: Se o bem possuir data de baixa (`write_off_date`), a depreciação é congelada no mês da baixa.
  5. **Terrenos e Categorias Não Depreciáveis**: Ativos com vida útil igual a 0 possuem taxa 0%, depreciação mensal e acumulada zeradas e VCL igual ao valor de aquisição.
  6. **Tabela de Categorias Fiscais Parametrizável**: Criada a entidade `asset_depreciation_category` populada com as 7 categorias oficiais da Receita Federal (Computadores e periféricos, Veículos, Máquinas e equipamentos, Móveis e utensílios, Instalações, Edificações e Terrenos). Rota `GET /api/v1/asset-evaluations/depreciation-categories/` permite que novas taxas ou categorias sejam configuradas sem alterar o código.
  7. **Endpoint de Simulação / Cálculo**: Rota `POST /api/v1/asset-evaluations/calculate-vcl/` que calcula em tempo real o VCL e seus parâmetros.
  8. **UI FO-PAT-02 Modernizada**: Seletor de Categoria de Depreciação fiscal, campo de Data de Referência (com padrão na data atual e flexibilidade para fechamentos mensais), campo de Valor Residual, e painel de demonstrativo com os 4 novos campos (Depreciação mensal, Meses depreciados, Depreciação acumulada e Valor contábil líquido).
  9. **Validação Rigorosa de Testes**: 100% de conformidade com os 8 cenários oficiais de teste de Beatriz Cunha em `test_vcl_calculation.py` e testes de integração de API em `test_asset_evaluation.py` (32 testes passando).

## [2026-09-24] - Ajustes e Correções em Avaliação de Ativo (FO-PAT-02) e Análise de Compras (FO-AD-01)
- **Descrição**: Atendimento ao pacote de 9 correções e ajustes solicitados para o Formulário de Avaliação Técnica e Descarte de Ativo (FO-PAT-02) e o Formulário de Análise de Compras (FO-AD-01).
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/lib/utils.ts`
  - `solutis-agile-frontend/src/components/common/date-input/index.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/identification-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/components-matrix-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/evaluation-form.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-suppliers-quote.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-items-detail.tsx`
  - `solutis-agile-frontend/src/services/api/purchase-process.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessForm.ts`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_procurement/src/api/v1/schemas/purchase_process.py`
  - `solutis_procurement/src/api/v1/routers/purchase_process.py`
  - `solutis_procurement/src/supplier/tests/test_purchase_process.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Formulário de Ativo (FO-PAT-02)**:
    1. **Autopreenchimento por Tombo/Série**: Aprimorada a busca `find_asset_by_identifier` no `solutis_manager_back` com correspondência exata prioritária e busca parcial normalizada, retornando data de aquisição do ativo original, valor de aquisição, centro de custo, unidade, tipo e marca/modelo. No frontend (`identification-section.tsx`), integração completa preenchendo todos os campos vinculados.
    2. **Correção de Datas no Calendário**: Corrigido bug de fuso horário onde qualquer data selecionada subtraía 1 dia (UTC para UTC-3). `formatDateToLocalYMD` agora formata strings ISO/YMD diretamente via regex sem instanciar Date UTC, `parseLocalDateValue` converte para meio-dia local (`12:00:00`), e `DateInput` normaliza de forma segura.
    3. **Matriz de Reaproveitamento de Componentes**: Permitida a limpeza individual dos campos da linha (`RotateCcw`), limpeza de toda a matriz (`Eraser`), e exclusão de linhas com keys estáveis; componentes em branco são descartados automaticamente no envio.
    4. **Fórmula do Valor Contábil Líquido**: Implementado cálculo automático `calculateNetBookValue` considerando valor de aquisição, data de aquisição e vida útil contábil (anos). Se o tempo de uso ultrapassar a vida útil (100% depreciado / fora do escopo contábil), o valor contábil líquido é automaticamente fixado em R$ 0,00, com badge explicativa e botão "Fórmula" para recálculo rápido.
    5. **Persistência de Anexos**: Corrigido fluxo de upload onde `pendingUploads` eram descartados ao salvar rascunhos ou aprovar. `updateMutation.onSuccess` e `approveMutation.onSuccess` agora realizam o envio automático de todos os arquivos pendentes via `uploadEvaluationAttachment`.
    6. **Persistência da Aprovação Final**: Corrigido `approve_evaluation` no backend para preservar o `approver_name` informado no formulário/usuário em vez de sobrescrever incondicionalmente pelo username logado.
    7. **Validação Completa de Persistência**: Validada e confirmada a persistência e recuperação de todas as seções (Identificação, Matriz de Peças, ESG, Financeira, Gestão Patrimonial, Aprovações e Anexos) com 21 testes automatizados passando no `solutis_manager_back`.
  - **Análise de Compras (FO-AD-01)**:
    8. **Decimais em Cotação e Itens**: Adicionada função de parsing `parseCurrencyInput`, `parseCurrencyOrNull` e `parseQuantityInput` com `decimalSeparator=","`, `thousandSeparator="."` e `decimalScale={2}` no `tab-suppliers-quote.tsx` e `tab-items-detail.tsx`, permitindo digitação fluida de casas decimais com vírgula ou ponto sem zerar o campo.
    9. **Persistência da Recomendação Final**: Adicionado campo `decisao` em `PurchaseProcessDecisionIn` e persistência de `proc.decision` no endpoint `decide_purchase_process` (`solutis_procurement`). No frontend (`usePurchaseProcessForm.ts`), `decisionMutation` pré-salva os dados do formulário e repassa `decisao` com `recomendacao`, mantendo o cache e o formulário perfeitamente sincronizados sem perda de dados. Testes atualizados e validados.

## [2026-09-21] - Deploy Remoto de Correções e Melhorias dos Formulários (FO-PAT-02 e FO-AD-01)
- **Descrição**: Commit, push para `main` e deploy remoto executado com sucesso no servidor de produção `Solutis` (`172.21.3.225`), atualizando os containers `solutis-agile-frontend-prod` (v2.7.18), `solutis-manager-back-prod` (v1.26.18) e `solutis-procurement-prod` (v2.18.6).
- **Commit**: `c4725cb` (`feat: correções e melhorias nos formulários FO-PAT-02 e FO-AD-01 e bump de versões`)
- **Containers Atualizados**:
  - `solutis-agile-frontend-prod` (`2.7.18`)
  - `solutis-manager-back-prod` (`1.26.18`)
  - `solutis-procurement-prod` (`2.18.6`)

## [2026-09-21] - Correções e Melhorias dos Formulários de Avaliação Técnica (FO-PAT-02) e Compras (FO-AD-01)
- **Descrição**: Implementação completa das correções e melhorias dos apontamentos gravados em 18/09/2026 para os formulários de Avaliação Técnica e Descarte (FO-PAT-02) e Compras (FO-AD-01), abrangendo os bloqueadores críticos (F1-11, F1-12, F1-25, F2-02, F1-16/20/21), ajustes de usabilidade (F1-01 a F1-26, F2-01 a F2-05), alinhamentos entre formulários (AL-01 a AL-04), criação da rota de busca/autopreenchimento por tombo ou série (`/search-asset/`), exclusão de avaliações (`DELETE /{id}/`), e script utilitário de expurgo dos dados mockados de teste.
- **Arquivos afetados**:
  - `solutis_procurement/src/api/v1/schemas/purchase_process.py`
  - `solutis_procurement/src/api/v1/routers/purchase_process.py`
  - `solutis_procurement/src/supplier/tests/test_purchase_process.py`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/alembic/versions/2026-09-21_210000_add_unregistered_and_acquisition_date_to_asset_evaluation.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/src/asset_evaluation/router.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis-agile-frontend/src/services/api/asset-evaluation.ts`
  - `solutis-agile-frontend/src/lib/utils.ts`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-identification.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-supplier-evaluation.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/identification-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/components-matrix-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/esg-weight-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/compliance-attachments-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/approvals-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/document-control-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/asset-management-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationList.ts`
  - `solutis-agile-frontend/src/components/asset-evaluations/evaluations-table.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/index.tsx`
  - `.agents/scripts/clean_test_data.py` [NOVO]
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Módulo de Compras (FO-AD-01)**:
    - **F2-02**: Correção da perda de dados de fornecedores e cotações (`prazoEntrega`, `validadeProposta`, `condPagamento`) e comprador responsável através da herança de `CamelSchema` e serialização correta por aliases `by_alias=True` no `solutis_procurement`.
    - **F2-01 / AL-03**: Padronização do campo Centro de Custo como Select com busca conectado ao hook `useCostCenterOptions`.
    - **F2-03 & F2-04**: Autopreenchimento automático da Razão Social e CNPJ do fornecedor aprovado e do Objeto da Compra na aba de Avaliação de Fornecedores, com seletor rápido para múltiplos participantes.
  - **Módulo de Avaliação Técnica e Descarte (FO-PAT-02)**:
    - **F1-03 & F1-06**: Remoção do seletor avulso de vínculo de ativo e integração do autopreenchimento diretamente nos campos de Nº Patrimônio (Tombo) e Número de Série via novo endpoint `GET /api/v1/asset-evaluations/search-asset/?query=...`.
    - **F1-04**: Suporte a ativo não tombado através de toggle ("Sem número de patrimônio") com campo livre para descrição do bem.
    - **F1-05 & F1-07**: Reordenação visual da seção de identificação trazendo tombo, série e descrição no topo prioritário.
    - **F1-08 / AL-03**: Centro de Custo transformado em Select com busca padronizado com compras.
    - **F1-09**: Unidade padronizada com opções fixas `["Salvador", "São Paulo"]`.
    - **F1-10**: Inclusão de "Impressora" nas opções pré-definidas de Tipo de Ativo.
    - **F1-02 / AL-02**: Resolução definitiva do bug de fuso horário nas datas com funções `formatDateToLocalYMD` e `parseLocalDateValue`.
    - **F1-14**: Remoção da trava que impedia a exclusão da primeira linha na matriz dinâmica de componentes.
    - **F1-15**: Autopreenchimento do peso de reciclagem a partir do peso descartado.
    - **F1-16**: Cálculo reativo do percentual de reaproveitamento ESG em tempo real na tela.
    - **F1-17**: Autocomplete de empresas parceiras de descarte com autopreenchimento imediato do CNPJ correspondente.
    - **F1-18, F1-19, F1-20 & F1-21**: Autopreenchimento do valor original de aquisição, inclusão do campo Data de Aquisição do bem, cálculo dinâmico do Tempo de Utilização ("X anos e Y meses") e cálculo reativo da economia estimada.
    - **F1-22 & F1-23**: Textos dos status de anexos esclarecidos para "Salvo no servidor" (verde) e "Aguardando envio ao salvar" (azul).
    - **F1-11, F1-12, F1-25 & F1-26**: Persistência de dados correntes no payload de aprovação e baixa, preservação total de campos nos rascunhos salvos e feedbacks amigáveis com confirmação clara.
    - **F1-01 / AL-04**: Ajuste no cálculo dos indicadores do Painel Executivo para incluir todas as avaliações ativas (não canceladas).
    - **AL-01**: Adição de funcionalidade de exclusão de avaliações técnicas (`DELETE /asset-evaluations/{id}/`) na listagem com modal de confirmação.
  - **Higienização de Dados**:
    - Criação de `.agents/scripts/clean_test_data.py` com modos `--dry-run` e `--execute` para expurgo dos dados de teste inseridos em 18/09/2026 e restauração dos ativos baixados indevidamente.

## [2026-09-18] - Documentação da Arquitetura dos Serviços, Diagrama Completo e Exportação em Imagem
- **Descrição**: Criação do arquivo `architecture.md`, `architecture.html`, e atualização de `.spec/architecture.md` com o diagrama de arquitetura do ecossistema Solutis Agile. Geração e exportação dos diagramas em formatos de alta resolução `architecture.png` (3017x2541) e vetorizado `architecture.svg`. Correção da sintaxe de link Mermaid bidirecional/reverso para compatibilidade total com renderizadores estritos.
- **Arquivos afetados**:
  - `architecture.md`
  - `architecture.html`
  - `architecture.png`
  - `architecture.svg`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - Exportação de imagem PNG em alta resolução e SVG vetorial para visualização direta sem necessidade de compilador Mermaid.
  - Correção de sintaxe Mermaid de direção de fluxo SSE entre `FLOW_BACK` e `TASKVIEW_FRONT`.
  - Centralização e clareza visual da infraestrutura em containers Docker.
  - Especificação explícita do fluxo Nginx com roteamento `/taskview` para o container `solutis-taskview-prod`.
  - Mapeamento completo dos bancos de dados, mensageria e fluxos assíncronos.

## [2026-09-16] - Ativação do SSO Azure Entra ID e Correções de Rotas/Linter (Backend v1.26.17 e Frontend v2.7.17)
- **Descrição**: Ativação e configuração da integração de Single Sign-On (SSO) corporativo com Microsoft Entra ID (Azure AD) em produção. Regeneração da árvore de rotas tipadas do TanStack Router (`src/routeTree.gen.ts`) para incluir a rota de callback SSO `/auth/callback/azure`, resolvendo erros de tipagem TypeScript e de compilação. Correção e ordenação automática de imports com `simple-import-sort` via ESLint nos componentes de avaliações e processos de compra.
- **Arquivos afetados**:
  - `solutis_manager_back/pyproject.toml`
  - `solutis-agile-frontend/package.json`
  - `solutis-agile-frontend/package-lock.json`
  - `solutis-agile-frontend/src/routeTree.gen.ts`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/approvals-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/asset-management-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/technical-evaluation-section.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-decision-approval.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-identification.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-items-detail.tsx`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessCalculations.test.ts`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Rotas e Tipagem**:
    - Inclusão da rota `AuthCallbackAzureRoute` (`/auth/callback/azure`) no `routeTree.gen.ts`.
    - Resolução dos erros de tipagem em `Route.useSearch()`, garantindo o reconhecimento de `code`, `state` e `error`.
  - **Qualidade de Código**:
    - Autofix de importações via `npm run lint:fix`.
    - Validação total de tipos com `npm run typecheck` (`tsc -b`) passando com 0 erros e 0 warnings.
  - **Versão**:
    - `solutis-agile-frontend`: incrementado de `2.7.16` para `2.7.17`.

## [2026-09-15] - Correção no Envio de Termo de Responsabilidade para o Clicksign (Backend v1.26.16 e Frontend v2.7.16)
- **Descrição**: Resolução de falha ao enviar Termo de Responsabilidade para assinatura no Clicksign a partir da tela de edição do Termo (`/terms/edit/:id`). A requisição falhava com `404: {'field': 'documentId', 'error': 'Contrato não encontrado'}` porque o frontend enviava o ID do Termo (`id`) em vez do ID do documento associado (`lendingTermData.document`). Além disso, no backend, foi adicionado suporte defensivo com fallbacks automáticos para os signatários de termos (`signer_email` e `principal_email_signer`) que estavam nulos no banco de dados.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routes/_dashboard/terms/edit/$id.tsx`
  - `solutis-agile-frontend/package.json`
  - `solutis_manager_back/src/document/service.py`
  - `solutis_manager_back/src/term/service.py`
  - `solutis_manager_back/src/term/schemas.py`
  - `solutis_manager_back/src/tests/test_document_sign.py`
  - `solutis_manager_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Frontend (`terms/edit/$id.tsx`)**:
    - Corrigido `handleSendToClicksign` para enviar o `documentId` correto: `lendingTermData.documentRevoke` na aba de distrato (`activeTab === 'revoke'`) e `lendingTermData.document` nas demais abas.
    - Exibição de notificação amigável e segura caso o documento não esteja disponível, sem expor dados técnicos.
    - Atualizado o método `isEnableSendToClicksign()` e a propriedade `disabled` do botão `[Enviar via Clicksign]` para respeitar o estado do documento da aba ativa e a data de assinatura.
    - Invalidação automática da query de cache `fetchLendingTerm` após sucesso no envio.
  - **Backend (`document/service.py`)**:
    - Adicionado fallback para `signer_email = term.signer_email or employee.email` e `principal_signer = term.principal_email_signer or "carla.anunciacao@solutis.com.br"`.
    - Validação com erro 400 amigável caso o colaborador não possua e-mail para assinatura.
    - Validação de retorno com erro 502 caso o Clicksign falhe na criação do envelope ou documento quando `DISABLE_CLICKSIGN=False`.
  - **Backend (`term/service.py` e `term/schemas.py`)**:
    - Descomentada e ativada a persistência de `signer_email` e `principal_email_signer` em `create_term` e `update_term`.
    - Adicionado `default=None` aos campos de `UpdateTermSchema` para garantir compatibilidade retroativa com payloads parciais.
  - **Testes (TDD)**:
    - Adicionados novos testes unitários em `solutis_manager_back/src/tests/test_document_sign.py`: envio de Termo válido, fallback seguro de e-mails para termos existentes e validação de 400 para colaborador sem e-mail.
  - **Versões**:
    - `solutis-agile-frontend`: incrementado de `2.7.15` para `2.7.16`.
    - `solutis-manager-back`: incrementado de `1.26.15` para `1.26.16`.

## [2026-09-15] - Deploy Remoto em Produção: Manager Backend v1.26.15 (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado no servidor de produção Solutis (`172.21.3.225`) via SSH com `remote_deploy.py`. Sincronizada a branch `main` via `git checkout main && git pull origin main` e executado o pipeline `./deploy.sh`, realizando o build da imagem Docker do `solutis_manager_back` (v1.26.15) e a recriação do container `solutis-manager-back-prod`.
- **Serviços Atualizados e Implantados**:
  - `solutis-manager-back` (v1.26.15): Imagem Docker reconstruída com as validações defensivas do Clicksign e documentos deletados; contêiner `solutis-manager-back-prod` recriado e em execução saudável.
  - Demais serviços (`solutis-procurement`, `solutis-report`, `solutis-flow-back`, `solutis-sync`, `solutis-agile-frontend`, `solutis-taskview`): Sem alterações pendentes de versão (mantidos operacionais e estáveis).
- **Status da Execução**: Sucesso (Exit code 0).

## [2026-09-15] - Validação Defensiva no Envio para Clicksign e Documentos Excluídos (Manager Backend v1.26.15)
- **Descrição**: Resolução de erro HTTP 500 (`AttributeError: 'NoneType' object has no attribute 'employee'`) no endpoint `POST /api/v1/documents/send/clicksign/`. Foram implementadas verificações defensivas no método `sign_document` para validar a existência do comodato (`lending`) ou termo (`term`) antes de acessar seus atributos e colaboradores, validação de número mínimo de testemunhas, além de filtrar documentos excluídos (`deleted == 0`) no método `__get_document_or_404`. Também foi blindado o bloco de captura de exceções para evitar `UnboundLocalError` ao logar variáveis não instanciadas.
- **Arquivos afetados**:
  - `solutis_manager_back/src/document/service.py`
  - `solutis_manager_back/src/tests/test_document_sign.py` [NOVO]
  - `solutis_manager_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Filtro de Documentos Ativos (`__get_document_or_404`)**:
    - Agora filtra explicitamente `(DocumentModel.deleted.is_(False)) | (DocumentModel.deleted.is_(None))`, retornando HTTP 404 limpo caso o documento tenha sido marcado como deletado.
  - **Validações Defensivas em `sign_document`**:
    - Verificação explícita de nulidade para `lending` e `term` antes de acessar `.employee`, retornando HTTP 404 amigável com mensagem explicativa em vez de disparar erro 500.
    - Validação de colaborador existente (`employee`) retornando HTTP 400 amigável caso não encontrado.
    - Validação de pelo menos 2 testemunhas cadastradas no comodato antes do envio para o Clicksign, prevenindo `IndexError` no array de testemunhas.
    - Inicialização preventiva de `document`, `lending`, `term`, `employee`, `signed_doc_id` e `envelope_id` como `None` no topo da função, eliminando o risco de `UnboundLocalError` durante a formatação dos logs de erro no bloco `except Exception`.
  - **Testes Automatizados (TDD)**:
    - Criado arquivo de testes unitários `src/tests/test_document_sign.py` cobrindo 100% dos cenários de documento inexistente (404), documento deletado (404), comodato órfão/não encontrado (404), termo órfão/não encontrado (404) e fluxo de sucesso com mocks da API do Clicksign.
  - **Versão**:
    - `solutis-manager-back`: incrementado para `1.26.15`.

## [2026-09-14] - Correção na Atualização de Usuários e Mudança de Perfil (Manager Backend v1.26.14 e Frontend v2.7.15)
- **Descrição**: Correção de erros que impediam a atualização de usuários e a alteração de seus perfis (ex: MASTER) na interface do sistema. Foram corrigidos null checks na camada de serviço (`user.group` e `user.employee` nulos), redirecionamentos HTTP 307 causados por ausência de trailing slashes nas rotas do frontend e tratadas entradas vazias de seleção nos schemas Pydantic.
- **Arquivos afetados**:
  - `solutis_manager_back/src/auth/service.py`
  - `solutis_manager_back/src/auth/schemas.py`
  - `solutis_manager_back/src/auth/router.py`
  - `solutis_manager_back/src/backends.py`
  - `solutis_manager_back/src/tests/test_auth.py`
  - `solutis_manager_back/pyproject.toml`
  - `solutis-agile-frontend/src/services/api/user.ts`
  - `solutis-agile-frontend/src/components/users/table.tsx`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Tratamento de Referências Nulas (`service.py`)**:
    - `update_user` agora valida defensivamente se `user.group` e `user.employee` não são `None` antes de acessar `user.group.id` ou `user.employee.id`, evitando `AttributeError: 'NoneType' object has no attribute 'id'` que causava erro 500 ao atualizar usuários vindos do Azure SSO ou sem perfil prévio.
    - Sincronização explícita em memória das instâncias `user.group = group` e `user.employee = employee` ao alterar o `group_id` / `employee_id`, assegurando retorno com o perfil atualizado em `serialize_user`.
    - `serialize_user` e `serialize_group` agora tratam `user.group` ou `group.permissions` nulos de forma segura sem lançar exceções.
  - **Validação de Schemas Pydantic (`schemas.py`)**:
    - Adicionado `@field_validator("group_id", "employee_id", mode="before")` em `UserUpdateSchema` convertendo strings vazias `""` (enviadas por selects desmarcados no Mantine) em `None`.
    - `UserSerializerSchema.group` tornado `Optional[GroupSerializerSchema] = None` para compatibilidade total com usuários sem grupo.
  - **Resolução de Redirecionamento 307 e Trailing Slashes**:
    - Frontend (`api/user.ts` e `components/users/table.tsx`): Atualizado para incluir a barra final (`/auth/users/${id}/`), evitando redirecionamento `307 Temporary Redirect` que provocava falha no CORS ou perda de cabeçalhos de autorização no navegador.
    - Backend (`router.py`): Registrados aliases sem barra final (`/users/{user_id}`) para `PATCH` e `GET`, garantindo atendimento direto a clientes HTTP legados ou sem barra.
  - **Segurança e Verificação de Permissões (`backends.py`)**:
    - `PermissionChecker.has_permissions` protegido contra `user.group` sendo `None`.
  - **Testes Automatizados (`test_auth.py`)**:
    - Implementados novos testes de atualização com perfil inicialmente nulo, atualização sem barra final e envio de IDs como string vazia, atingindo 100% de aprovação (20 testes passando).
  - **Versões**:
    - `solutis-manager-back`: incrementado para `1.26.14`.
    - `solutis-agile-frontend`: incrementado para `2.7.15`.

## [2026-09-12] - Sincronização de Fornecedores em Produção e Persistência do CSV (Procurement v2.18.5)
- **Descrição**: Execução com sucesso do comando de sincronização de fornecedores (`python manage.py sync_suppliers`) diretamente no contêiner `solutis-procurement-prod` do servidor de produção Solutis (`172.21.3.225`). Foram processados e sincronizados 39 fornecedores ativos com integração ao banco TOTVS (totalizando 44 fornecedores no banco com seus dados bancários, de pagamento e classificação de risco). Adicionada a inclusão explícita de `COPY ./data /app/data` e `COPY ./fornecedores.csv /app/fornecedores.csv` no `solutis_procurement/Dockerfile` e o mapeamento de volumes correspondente no `docker-compose.prod.yml` para garantir que o arquivo CSV esteja disponível em todos os futuros builds e deploys.
- **Arquivos afetados**:
  - `solutis_procurement/Dockerfile`
  - `docker-compose.prod.yml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Execução em Produção**: Comando `python manage.py sync_suppliers` executado via SSH no contêiner `solutis-procurement-prod`, resultando na sincronização com êxito de todos os fornecedores ativos do TOTVS baseados na lista do arquivo CSV.
  - **Persistência de Arquivos de Entrada**: `Dockerfile` e `docker-compose.prod.yml` atualizados com cópia e volumes para `/app/fornecedores.csv` e `/app/data`, assegurando que atualizações manuais no host ou recompilações de container carreguem automaticamente os arquivos de dados.

## [2026-09-12] - Deploy Remoto em Produção: Procurement v2.18.5 (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado no host de produção Solutis (`172.21.3.225`). Foi sincronizada a branch `main` no servidor via `git pull` e executado o pipeline `./deploy.sh`, realizando a compilação da nova imagem Docker do microsserviço `solutis_procurement` (v2.18.5) e a recriação do contêiner `solutis-procurement-prod` com suporte completo à sincronização dinâmica via CSV.
- **Serviços Atualizados e Implantados**:
  - `solutis-procurement` (v2.18.5): Rebuild da imagem Docker com Python 3.13, pacotes MariaDB/SSL e dependências `uv`, com contêiner `solutis-procurement-prod` recriado e iniciado com sucesso.
  - Demais serviços (`solutis-agile-frontend`, `solutis-taskview`, `solutis-sync`, `solutis_manager_back`, `solutis-report`, `solutis-flow-back`): Sem alterações de versão pendentes (mantidos operacionais e estáveis).
- **Status da Execução**: Sucesso (Exit code 0). Todos os serviços e contêineres do ecossistema operando normalmente.

## [2026-09-12] - Entrada Dinâmica via CSV na Sincronização de Fornecedores (Procurement v2.18.5)
- **Descrição**: Parametrização da sincronização de fornecedores do TOTVS no microsserviço `solutis_procurement` para aceitar a entrada de dados (nome, cnpj e grau de risco) a partir de arquivo CSV, eliminando a dependência de CNPJs e graus de risco estáticos no código (`_risk_mapping`). Criados os arquivos CSV contendo os dados reais correspondentes aos registros antes fixados em hard code, adicionado suporte a argumento de linha de comando (`--csv-file`) no comando de gerenciamento do Django (`sync_suppliers`), suporte a path customizado via API e implementada suíte de testes unitários.
- **Arquivos afetados**:
  - `solutis_procurement/data/fornecedores.csv` [NOVO]
  - `solutis_procurement/fornecedores.csv` [NOVO]
  - `solutis_procurement/src/sync/services/supplier_sync.py`
  - `solutis_procurement/src/sync/management/commands/sync_suppliers.py`
  - `solutis_procurement/src/sync/views.py`
  - `solutis_procurement/src/sync/tests/__init__.py` [NOVO]
  - `solutis_procurement/src/sync/tests/test_supplier_sync.py` [NOVO]
  - `solutis_procurement/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Arquivo CSV de Entrada (`fornecedores.csv`)**:
    - Criado e atualizado com as colunas `nome,cnpj,grau_de_risco` contendo os 43 fornecedores da lista operacional (Antonio Jorge Palma, 99 Tecnologia, Advocacia Tavares Novis, Alelo, Allya, Bahia Solar, Clicksign, Max Confiável, Scansource, Serasa, Uber, Swile, OLIVA com risco BAIXO, ALGAR com risco MÉDIO e Telefônica Brasil S.A com risco MÉDIO, etc.).
  - **Serviço de Sincronização (`SupplierSyncService`)**:
    - Construtor aceita `csv_path` opcional com resolução automática em `settings.BASE_DIR / "data" / "fornecedores.csv"`, `fornecedores.csv` ou caminho customizado.
    - Leitura resiliente suportando delimitadores vírgula `,` e ponto e vírgula `;`, normalização de cabeçalhos (`nome`, `razao_social`, `cnpj`, `tax_id`, `grau_de_risco`, `risk_level`) e acentuação de grau de risco (`MÉDIO` / `MEDIO`).
    - Query do TOTVS `WHERE ATIVO = 1 AND CGCCFO IN (...)` agora recebe dinamicamente a lista de CNPJs carregados do CSV, prevenindo execuções com listas vazias.
    - `_create_supplier` e `_update_supplier` aplicam o grau de risco mapeado no `DomRiskLevel` e usam o nome do CSV como fallback para `trade_name` e `legal_name`.
  - **Django Management Command (`manage.py sync_suppliers`)**:
    - Adicionado suporte ao argumento `--csv-file` (ou `--csv`) para permitir apontar qualquer arquivo CSV durante a execução manual.
  - **API View (`SupplierSyncView`)**:
    - Aceita parâmetro opcional `csv_path` no corpo da requisição POST.
  - **Testes Unitários**:
    - Implementado `test_supplier_sync.py` validando o carregamento do CSV padrão, CSV customizado com vírgula e ponto-e-vírgula, montagem da query TOTVS e persistência de risco/nome.
  - **Versão**:
    - Incrementada para `2.18.5` no `pyproject.toml`.

- **Descrição**: Remoção da rotina de seed prévio no startup do backend (`lifespan`). O sistema agora opera sem dados pré-carregados, permitindo que todas as entidades sejam criadas dinamicamente pelos fluxos operacionais da aplicação.
- **Arquivos afetados**:
  - `solutis_flow_back/src/main.py`
  - `solutis_flow_back/src/tests/test_users_and_seed.py`
  - `solutis_flow_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - `main.py`: Removido o import e a chamada de `seed_database(session)` no ciclo de vida `lifespan`.
  - `test_users_and_seed.py`: Adaptado para validar endpoints vazios/dinâmicos sem dependência do arquivo excluído `seed.py`.
  - Incremento de versão do `solutis-flow-back` para `0.1.3`.

## [2026-09-12] - Liberação da Rota Proxy de Usuários do TaskView (Manager Backend v1.26.13)
- **Descrição**: Resolução do erro HTTP 403 Forbidden ("Acesso não configurado ou rota inválida para este microsserviço") ao consultar a rota `/api/v1/proxy/flow/v1/users`. Incluída a rota `users` no regex de rotas autorizadas para o microsserviço `flow` no Proxy Gateway do `solutis_manager_back`, permitindo o carregamento dinâmico dos colaboradores no frontend do TaskView.
- **Arquivos afetados**:
  - `solutis_manager_back/src/proxy/routes.py`
  - `solutis_manager_back/src/tests/test_proxy_gateway.py`
  - `solutis_manager_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - `routes.py`: Atualizado o `path_pattern` do microsserviço `flow` para `r"^/v1/(demands|events|areas|cost-centers|projects|dashboard|acl|users)(/.*)?$"`.
  - `test_proxy_gateway.py`: Adicionada asserção de teste garantindo roteamento e correspondência para `v1/users`.
  - Incremento de versão do `solutis_manager_back` para `1.26.13`.

## [2026-09-12] - Dashboard Dinâmico com Banco de Dados e Tema Escuro (TaskView v0.1.9 e Flow Back v0.1.2)
- **Descrição**: Dinamização integral do Solutis TaskView (`solutis-flow`), garantindo que toda a aplicação consuma as informações de demandas, métricas, centros de custo, áreas, projetos e usuários diretamente dos serviços backend (`solutis_flow_back` / PostgreSQL `flow_db`), sem dados estáticos mockados. Adequação visual completa do Dashboard ao tema escuro oficial da aplicação (Dark Theme), com cards `bg-slate-900/80`, bordas `border-slate-800`, textos `text-slate-100`/`text-slate-400` e gráficos Recharts com grids, eixos e tooltips escuros.
- **Arquivos afetados**:
  - `solutis-flow/src/components/Dashboard.tsx`
  - `solutis-flow/src/context/FlowContext.tsx`
  - `solutis-flow/src/App.tsx`
  - `solutis-flow/src/hooks/useDemands.ts`
  - `solutis-flow/src/hooks/useProjects.ts`
  - `solutis-flow/src/hooks/useUsers.ts`
  - `solutis-flow/src/hooks/useOrganizationData.ts`
  - `solutis-flow/src/services/api.ts`
  - `solutis-flow/package.json`
  - `solutis_flow_back/src/seed.py`
  - `solutis_flow_back/src/main.py`
  - `solutis_flow_back/src/api/v1/__init__.py`
  - `solutis_flow_back/src/api/v1/demands.py`
  - `solutis_flow_back/src/api/v1/users.py`
  - `solutis_flow_back/src/tests/test_users_and_seed.py`
  - `solutis_flow_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Dashboard & UI**:
    - Fundo e containers convertidos de `bg-white` para `bg-slate-900/80 backdrop-blur-xs border-slate-800`.
    - Todos os gráficos Recharts adaptados para dark mode (`CartesianGrid stroke="#1e293b"`, `XAxis`/`YAxis stroke="#64748b"`, `Tooltip` dark `#0f172a`).
    - Todos os indicadores (Top KPIs, Volume por Área, Carga por Centro de Custo, Status, Esforço Real vs Estimado, Hotlist de SLA, Produtividade da Equipe) calculados 100% dinamicamente a partir dos dados do banco.
    - Avatares da equipe substituídos pelo componente vetorial genérico `UserIcon` (`lucide-react`).
    - Insights de produtividade computados dinamicamente com base nas estatísticas das demandas do banco.
  - **Frontend Flow Architecture**:
    - `useDemands.ts` e `useProjects.ts`: Ajustados para aceitar respostas de array do backend diretamente no estado, sem ficar preso em dados simulados do `mockData`.
    - Criados hooks `useUsers` e `useOrganizationData` para carregar dinamicamente usuários, áreas e centros de custo do backend.
    - `FlowContext.tsx` e `App.tsx`: Propagação global de dados dinâmicos para todas as abas (`Portal`, `Dashboard`, `DemandList`, `KanbanBoard`, `ProjectsView`, `ManagerApprovals`, `CalendarView`, `ContinuousImprovement`, `ReportsView` e modais).
    - Incremento de versão do `solutis-flow` para `0.1.9`.
  - **Backend Flow Architecture**:
    - Implementado seed inicial idempotente (`src/seed.py`) no `lifespan` do `solutis_flow_back` para garantir que o banco PostgreSQL `flow_db` possua áreas, centros de custo, projetos e demandas operacionais reais persistidas.
    - Criado endpoint `GET /api/v1/users` retornando os colaboradores operacionais e perfis de governança.
    - `list_demands`: Ajustado para fornecer visão corporativa irrestrita de demandas a gestores e administradores.
    - Criados testes automatizados em `test_users_and_seed.py` com 100% de sucesso.
    - Incremento de versão do `solutis_flow_back` para `0.1.2`.

## [2026-09-12] - Ícone Genérico de Usuário no Avatar do TaskView (v0.1.8)
- **Descrição**: Substituição das fotos de avatar de terceiros (Unsplash) por um ícone genérico vetorial de usuário (`UserIcon` do `lucide-react`) em todo o frontend do Solutis TaskView (`solutis-flow`), abrangendo a barra de status do usuário no cabeçalho (`RoleSwitcher`), o rodapé da sidebar de navegação (`App.tsx`) e a higienização de avatares salvos no `localStorage` e dados simulados.
- **Arquivos afetados**:
  - `solutis-flow/src/components/RoleSwitcher.tsx`
  - `solutis-flow/src/App.tsx`
  - `solutis-flow/src/hooks/useAuth.ts`
  - `solutis-flow/src/mockData.ts`
  - `solutis-flow/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - `RoleSwitcher.tsx`: Substituída a tag `<img>` por um círculo estilizado contendo o `UserIcon` de avatar genérico.
  - `App.tsx`: Atualizado o card inferior de perfil do usuário na sidebar com `UserIcon`.
  - `useAuth.ts`: Removido o fallback para URL externa do Unsplash e adicionada higienização de `flowta_user` no `localStorage`.
  - `mockData.ts`: Removidas URLs externas de avatares dos usuários padrão.
  - Incremento de versão do `solutis-flow` para `0.1.8`.

## [2026-09-12] - Estabilização da Conexão SSE e Eliminação de Cancelamentos no TaskView (v0.1.7)
- **Descrição**: Eliminação dos cancelamentos sucessivos de conexões Server-Sent Events (`(canceled)` no Network Tab do navegador) decorrentes de re-renders no frontend `solutis-flow`. Implementado padrão `useRef` para desacoplar a referência do listener `onEventReceived` do array de dependências do `useEffect`, garantindo uma conexão `EventSource` única, contínua e estável durante toda a sessão do usuário.
- **Arquivos afetados**:
  - `solutis-flow/src/hooks/useSSE.ts`
  - `solutis-flow/src/context/FlowContext.tsx`
  - `solutis-flow/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - `useSSE.ts`: Listener do evento SSE encapsulado em `handlerRef` (`useRef`), eliminando dependência de callbacks instáveis e mantendo a conexão persistente e ativa (`pending` no DevTools sem desconexões).
  - `FlowContext.tsx`: Callback de notificação e refresh memorizado via `useCallback`.
  - Incremento de versão do `solutis-flow` para `0.1.7`.

## [2026-09-12] - Correção dos Erros de Requisição do TaskView: Streaming SSE, Auth Query Param e Restauração do Flow Back (TaskView v0.1.6 e Manager Backend v1.26.12)
- **Descrição**: Resolução dos erros HTTP 502 Bad Gateway e 401 Unauthorized nas requisições do TaskView (`/dashboard/metrics`, `/projects`, `/demands` e `/events/stream`). Identificada e sanada a falha de autenticação PostgreSQL do contêiner `solutis-flow-back-prod`, adicionado suporte a autenticação por query parameter `token` no gateway de proxy do `solutis_manager_back`, implementado streaming com `StreamingResponse` para conexões SSE e incluído fallback resiliente de token a partir do `auth-store` no frontend `solutis-flow`.
- **Arquivos afetados**:
  - `solutis_manager_back/src/proxy/router.py`
  - `solutis_manager_back/src/proxy/service.py`
  - `solutis_manager_back/src/tests/test_proxy_gateway.py`
  - `solutis_manager_back/pyproject.toml`
  - `solutis-flow/src/hooks/useSSE.ts`
  - `solutis-flow/src/context/FlowContext.tsx`
  - `solutis-flow/src/services/api.ts`
  - `solutis-flow/package.json`
  - `.agents/skills/log-investigator/scripts/extract_logs.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Manager Backend Gateway (`solutis_manager_back`)**:
    - `router.py`: `get_proxy_authenticated_user` atualizado para extrair o token do query parameter `token` caso o header `Authorization` não esteja presente, habilitando conexões SSE via `EventSource`.
    - `service.py`: Implementado `proxy_stream_request` com `StreamingResponse`, `X-Accel-Buffering: no` e `Content-Type: text/event-stream` sem timeout de 30s para conexões em tempo real.
    - `test_proxy_gateway.py`: Adicionado teste unitário de autenticação via query param token no gateway com 100% de sucesso.
    - `pyproject.toml`: Versão incrementada de `1.26.11` para `1.26.12`.
  - **TaskView Frontend (`solutis-flow`)**:
    - `useSSE.ts`: Condicionada a conexão `EventSource` à presença de token válido e adicionado fallback de token a partir de `flowta_token` e `auth-store` do localStorage, evitando erros 401 prematuros.
    - `FlowContext.tsx`: Repassado `auth.token` ao hook `useSSE`.
    - `api.ts`: Função `getAuthHeaders` atualizada com fallback automático para `auth-store` do localStorage na inicialização da aplicação.
    - `package.json`: Versão incrementada de `0.1.5` para `0.1.6`.
  - **Infraestrutura Flow Backend no Servidor**:
    - Criado e configurado o usuário `flow_prod` com os privilégios necessários no banco `flow_db` do PostgreSQL (`solutis-flow-db-prod`), restabelecendo a conectividade e saúde dos contêineres `solutis-flow-back-prod` e `solutis-flow-worker-prod`.
  - **Ferramentas de Investigação**:
    - Atualizados os mapeamentos de contêineres em `extract_logs.py` para incluir `solutis-flow-back-prod` e `solutis-taskview-prod`.

## [2026-09-12] - Correção da Tela Branca, ErrorBoundary e Proxy do Flow (TaskView v0.1.5 e Manager Backend v1.26.11)
- **Descrição**: Resolução do erro de tela branca (`Cannot read properties of undefined (reading 'map')`) e das falhas 502 Bad Gateway no acesso ao TaskView (`/taskview/`). Adicionadas proteções defensivas com defaults e encadeamento seguro em todos os componentes de view, criado componente global de `ErrorBoundary`, implementada hidratação automática de sessão compartilhada a partir de `auth-store`/`profile-store` e ajustada a resolução de host do `solutis_flow_back` no gateway do `solutis_manager_back` e no `docker-compose.prod.yml`.
- **Arquivos afetados**:
  - `solutis-flow/src/components/ErrorBoundary.tsx` [NOVO]
  - `solutis-flow/src/components/Dashboard.tsx`
  - `solutis-flow/src/components/Portal.tsx`
  - `solutis-flow/src/components/DemandList.tsx`
  - `solutis-flow/src/components/KanbanBoard.tsx`
  - `solutis-flow/src/components/ProjectsView.tsx`
  - `solutis-flow/src/components/ManagerApprovals.tsx`
  - `solutis-flow/src/components/ContinuousImprovement.tsx`
  - `solutis-flow/src/components/ReportsView.tsx`
  - `solutis-flow/src/components/DemandDetail.tsx`
  - `solutis-flow/src/components/CreateDemandModal.tsx`
  - `solutis-flow/src/App.tsx`
  - `solutis-flow/src/hooks/useAuth.ts`
  - `solutis-flow/package.json`
  - `solutis_manager_back/src/proxy/config.py`
  - `solutis_manager_back/.env`
  - `solutis_manager_back/.env.example`
  - `solutis_manager_back/pyproject.toml`
  - `docker-compose.prod.yml`
  - `deploy.sh`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **TaskView Frontend (`solutis-flow`)**:
    - `ErrorBoundary.tsx`: Criado componente global para capturar falhas de renderização e oferecer restauração graciosa ao usuário, eliminando telas brancas não tratadas.
    - `App.tsx`: Envolvido no `ErrorBoundary` e corrigida a passagem de todas as props essenciais (`costCenters`, `areas`, `projects`, `users`, handlers) para todas as views e modais.
    - `Dashboard.tsx`, `Portal.tsx`, `DemandList.tsx`, `KanbanBoard.tsx`, `ProjectsView.tsx`, etc.: Adicionados valores de fallback padrão (`mockUsers`, `mockCostCenters`, `mockAreas`, `mockInitialProjects`), proteção contra datas nulas (`dueDate.split`) e encadeamento seguro em chamadas a `.map()`.
    - `useAuth.ts`: Adicionada detecção e hidratação automática do token e usuário a partir do `auth-store` e `profile-store` do Agile quando executando na mesma origem.
    - Versão incrementada de `0.1.4` para `0.1.5`.
  - **Manager Backend & Proxy Gateway (`solutis_manager_back`)**:
    - `config.py`: Implementado fallback inteligente para `FLOW_SERVICE_HOST` direcionando para `http://solutis-flow-back:8004/api` quando em container Docker (`/.dockerenv`).
    - `pyproject.toml`: Versão incrementada de `1.26.10` para `1.26.11`.
  - **Infraestrutura e Deploy**:
    - `docker-compose.prod.yml`: Configurado `FLOW_SERVICE_HOST: ${FLOW_SERVICE_HOST:-http://solutis-flow-back:8004/api}` no serviço `agile-back`.
    - `deploy.sh`: Adicionada sincronização automática de `FLOW_SERVICE_HOST` no arquivo `.env` do backend durante o deploy.

## [2026-09-12] - Deploy Remoto em Produção: Agile Frontend v2.7.14 e TaskView v0.1.4 (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado no host de produção Solutis (`172.21.3.225`). Foram reconstruídas e implantadas as novas imagens Docker do `solutis-agile-frontend` (v2.7.14) e do `solutis-flow` (`taskview-front`, v0.1.4), atualizando as variáveis de ambiente e habilitando a operação do TaskView sob o subpath `/taskview/` no proxy reverso do Nginx.
- **Serviços Atualizados e Implantados**:
  - `solutis-agile-frontend` (v2.7.14): Rebuild da imagem Docker com Vite/Nginx capturando a nova variável `VITE_FLOW_APP_URL=/taskview` e container `solutis-agile-frontend-prod` recriado.
  - `solutis-flow` / `taskview-front` (v0.1.4): Rebuild com multi-stage build com `base: '/taskview/'` e endpoints de API/SSE relativos (`/api/v1/proxy/flow/v1`), com container `solutis-taskview-prod` recriado na porta 3001.
  - `deploy.sh`: Atualizado pipeline para sincronizar automaticamente `VITE_FLOW_APP_URL=/taskview` no `.env` do frontend antes do build.
  - `solutis-sync` (v0.1.4), `solutis_manager_back` (v1.26.10), `solutis-procurement` (v2.18.4), `solutis-report` (v1.3.2) e `solutis_flow_back` (v0.1.1): Mantidos estáveis sem pendências.
- **Status da Execução**: Sucesso (Exit code 0). Todos os containers do ecossistema em execução saudável.

## [2026-09-11] - Deploy Remoto em Produção: TaskView v0.1.3, Agile Frontend v2.7.13 e Flow Backend v0.1.1 (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado no host de produção Solutis (`172.21.3.225`). Foram construídas as novas imagens Docker e provisionados os containers de frontend e da infraestrutura completa de backend de governança e eventos do TaskView/Flow.
- **Serviços Atualizados e Implantados**:
  - `solutis-agile-frontend` (v2.7.13): Imagem Docker compilada com Vite/Nginx contendo a nomenclatura atualizada para Solutis TaskView e container `solutis-agile-frontend-prod` em execução.
  - `solutis-flow` / `taskview-front` (v0.1.3): Imagem Docker compilada com multi-stage build sem referências a assets inexistentes e container `solutis-taskview-prod` provisionado na porta 3001.
  - `solutis_flow_back` (v0.1.1): Imagem Docker construída com Python 3.13 e `uv sync`, provisionamento automático dos containers de infraestrutura `flow-db` (PostgreSQL 16) e `flow-redis` (Redis 7), container de API `solutis-flow-back-prod` e worker assíncrono `solutis-flow-worker-prod`.
  - `solutis-sync` (v0.1.4), `solutis_manager_back` (v1.26.10), `solutis-procurement` (v2.18.4) e `solutis-report` (v1.3.2): Sem alterações pendentes de deploy (mantidos estáveis).
- **Status da Execução**: Sucesso (Exit code 0). Todos os containers do ecossistema em execução saudável.

## [2026-09-11] - Correção do Dockerfile e Criação do .dockerignore no TaskView (v0.1.3)
- **Descrição**: Remoção da instrução de cópia da pasta inexistente `assets/` no Dockerfile do `solutis-flow` (`taskview-front`), que ocasionava erro de checksum durante a compilação multi-stage no deploy remoto. Adicionado `.dockerignore` para otimização do contexto de build e incrementada a versão para `0.1.3`.
- **Arquivos afetados**:
  - `solutis-flow/Dockerfile`
  - `solutis-flow/.dockerignore`
  - `solutis-flow/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Docker Build do TaskView (`solutis-flow/Dockerfile`)**: Removida a linha `COPY assets/ ./assets/`, mantendo `COPY src/ ./src/` e assegurando build limpo e determinístico da imagem Docker.
  - **Otimização de Contexto (`solutis-flow/.dockerignore`)**: Criado arquivo para ignorar `node_modules`, `dist`, `.git` e arquivos `.env*`.
  - **Incremento de Versão**: `solutis-flow` atualizado de `0.1.2` para `0.1.3`.

## [2026-09-10] - Provisionamento Docker Compose Produção: TaskView, Flow Backend, PostgreSQL e Redis (v0.1.1 Flow Back)
- **Descrição**: Configuração do `docker-compose.prod.yml` para orquestrar em produção os novos serviços do ecossistema: `taskview-front` (`solutis-flow` na porta 3001), `flow-db` (PostgreSQL 16), `flow-redis` (Redis 7), `solutis-flow-back` (FastAPI na porta 8004) e `solutis-flow-worker` (Dramatiq). Criação do `Dockerfile` e `nginx.conf` de produção para o `solutis-flow`, inclusão do driver `psycopg2-binary` no backend e atualização do pipeline de deploy automatizado (`deploy.sh`).
- **Arquivos afetados**:
  - `docker-compose.prod.yml`
  - `solutis-flow/Dockerfile`
  - `solutis-flow/nginx.conf`
  - `solutis_flow_back/pyproject.toml`
  - `solutis_flow_back/uv.lock`
  - `solutis_flow_back/src/config.py`
  - `solutis_flow_back/.env.example`
  - `deploy.sh`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Docker Compose Produção (`docker-compose.prod.yml`)**:
    - Adicionados os serviços: `taskview-front` (porta 3001:80), `flow-redis` (porta 6379:6379 com volume `flow-redis-data`), `flow-db` (PostgreSQL 16 com volume `flow-postgres-data`), `solutis-flow-back` (porta 8004:8004 conectado a Postgres e Redis) e `solutis-flow-worker` (Dramatiq worker).
  - **Frontend TaskView (`solutis-flow`)**:
    - Criados `Dockerfile` multi-stage (Node 20 Alpine + Nginx Alpine) e `nginx.conf` com compressão gzip, cache de assets com hash e fallback SPA `try_files $uri /index.html;`.
  - **Backend Flow (`solutis_flow_back`)**:
    - Adicionada dependência `psycopg2-binary` para conexão nativa de alta performance ao PostgreSQL 16.
    - Atualizada versão para `0.1.1` e gerado `.env.example` com credenciais padrão.
  - **Pipeline de Deploy (`deploy.sh`)**:
    - Adicionados `solutis-flow` (`TASKVIEW_TAG`) e `solutis_flow_back` (`FLOW_BACK_TAG`) à lista de serviços monitorados, garantindo provisionamento automático de containers e banco nas atualizações de versão.

## [2026-09-10] - Parametrização de Variáveis de Ambiente do Gateway no TaskView (v0.1.2)
- **Descrição**: Configuração dinâmica das URLs de comunicação com o backend e gateway SSE no TaskView (`solutis-flow`) através das variáveis de ambiente `VITE_FLOW_GATEWAY_URL` e `VITE_FLOW_GATEWAY_SSE_URL`.
- **Arquivos afetados**:
  - `solutis-flow/src/services/api.ts`
  - `solutis-flow/src/hooks/useSSE.ts`
  - `solutis-flow/.env.example`
  - `solutis-flow/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis-flow` atualizado para `0.1.2`.
  - **Serviço de API (`api.ts`)**: `GATEWAY_BASE_URL` agora consome `(import.meta as any).env?.VITE_FLOW_GATEWAY_URL` mantendo fallback para `'http://localhost:8080/proxy/flow/v1'`.
  - **Stream de Eventos em Tempo Real (`useSSE.ts`)**: `GATEWAY_SSE_URL` agora consome `(import.meta as any).env?.VITE_FLOW_GATEWAY_SSE_URL` mantendo fallback para `'http://localhost:8080/proxy/flow/v1/events/stream'`.
  - **Exemplo de Ambiente (`.env.example`)**: Adicionadas `VITE_AGILE_APP_URL`, `VITE_FLOW_GATEWAY_URL` e `VITE_FLOW_GATEWAY_SSE_URL`.

## [2026-09-10] - Ajuste de Nomenclatura para Solutis TaskView (v2.7.13 / v0.1.1)
- **Descrição**: Atualização da identidade visual e nomenclatura de "Solutis Flow" para "Solutis TaskView" na seleção de produtos do frontend Agile (`solutis-agile-frontend`), bem como no cabeçalho e título do frontend TaskView (`solutis-flow`).
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/package.json`
  - `solutis-flow/src/App.tsx`
  - `solutis-flow/index.html`
  - `solutis-flow/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis-agile-frontend` atualizado para `2.7.13` e `solutis-flow` para `0.1.1`.
  - **Frontend Principal (`login/index.tsx`)**:
    - Card de produto atualizado para exibir `Solutis TaskView` e badge `TaskView Real-time`.
    - Botão de acesso atualizado para o texto `Acessar Solutis TaskView`.
  - **Frontend TaskView (`solutis-flow`)**:
    - Cabeçalho superior atualizado para `Solutis TaskView`.
    - Tag `<title>` da página atualizada para `Solutis TaskView | Governança Operacional e Demanda em Tempo Real`.

## [2026-09-10] - Deploy Remoto em Produção (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado para o frontend `solutis-agile-frontend` (v2.7.12) com a reativação do acesso ao Solutis Flow / TaskView.
- **Serviços Atualizados e Implantados**:
  - `solutis-agile-frontend` (v2.7.12): Rebuild completo da imagem Docker com Vite/Nginx e recriação do container `solutis-agile-frontend-prod`.
  - `solutis-sync` (v0.1.4), `solutis_manager_back` (v1.26.10), `solutis-procurement` (v2.18.4) e `solutis-report` (v1.3.2): Sem alterações pendentes (mantidos estáveis).
- **Status da Execução**: Sucesso (Exit code 0). Container `solutis-agile-frontend-prod` em execução saudável.

## [2026-09-10] - Reativação do Botão e Card de Acesso ao Solutis Flow / TaskView na Seleção de Produtos (v2.7.12)
- **Descrição**: Reativação do card e botão de acesso ao produto Solutis Flow (TaskView / Governança Operacional) na tela de seleção de produto pós-login, restabelecendo a navegação e o redirecionamento com handoff de autenticação JWT/User context para o frontend do Solutis Flow (`ENVIRONMENT.flowAppURL`).
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis-agile-frontend` atualizado de `2.7.11` para `2.7.12`.
  - **Reativação do Card e Botão Solutis Flow (`login/index.tsx`)**:
    - Removido o badge `Em breve` e mantido o badge oficial `Flow Real-time`.
    - Removidos os atributos `disabled` do botão e `cursor: not-allowed` com `opacity: 0.7` do card.
    - Restaurados os manipuladores `onClick={() => authData && redirectToFlow(authData)}` no botão e no card, com estilos de hover `hover:shadow-lg hover:border-violet-400` e `cursor: pointer`.

## [2026-09-10] - Deploy Remoto em Produção (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado para os microsserviços e frontends com novas alterações e correções.
- **Serviços Atualizados e Implantados**:
  - `solutis-agile-frontend` (v2.7.11): Rebuild completo da imagem de produção com Vite/Nginx e recriação do container `solutis-agile-frontend-prod`.
  - `solutis_manager_back` (v1.26.10): Rebuild da imagem Docker com `uv sync`, correções de upload de documentos assinados e recriação do container `solutis-manager-back-prod`.
  - `solutis-procurement` (v2.18.4): Rebuild da imagem Docker, estabilização dos modelos e testes, e recriação do container `solutis-procurement-prod`.
  - `solutis-report` (v1.3.2): Sem alterações pendentes de deploy (mantido estável).
- **Status da Execução**: Sucesso (Exit code 0). Todos os containers em execução saudável.

## [2026-09-10] - Correção do Upload de Comodatos e Distratos Assinados por Usuários Padrão (v1.26.10 / v2.7.11)
- **Descrição**: Resolução do erro 403 Forbidden ("Apenas usuários do grupo MASTER podem alterar o documento...") ao enviar contratos de comodato e distratos assinados no Agile. A validação de grupo MASTER foi corrigida para exigir privilégios MASTER apenas quando o documento já foi assinado e concluído (`is_already_signed = bool(signed_date is not None ...)`), permitindo que qualquer usuário com permissão de adicionar/editar documentos no módulo de comodato envie o arquivo assinado para comodatos e distratos em estado pendente. A ordem de execução também foi corrigida para validar permissões antes de persistência no banco e de gravação de arquivos em disco.
- **Arquivos afetados**:
  - `solutis_manager_back/src/document/service.py`
  - `solutis_manager_back/src/document/router.py`
  - `solutis_manager_back/src/tests/test_document_master_permissions.py`
  - `solutis_manager_back/pyproject.toml`
  - `solutis-agile-frontend/src/hooks/lending/useLendingDocuments.ts`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_manager_back`)**:
    - Em `upload_contract`, `upload_contract_fix` e `upload_revoke_contract`, a checagem de privilégio MASTER agora avalia `is_already_signed` verificando se o comodato/distrato já possui `signed_date`/`revoke_signed_date` definido ou status "Ativo"/"Distrato realizado".
    - Quando o comodato está em "Arquivo pendente" ou o distrato está em "Arquivo de distrato pendente" (com `signed_date` / `revoke_signed_date` nulos), o envio do documento assinado é permitido para qualquer usuário autenticado com permissão.
    - A validação de permissão foi movida para o início de cada método antes de invocar `upload_file`, persistir instâncias órfãs de `DocumentModel` ou alterar o status do ativo para `DISPONIVEL`.
    - Atualização dos decoradores `PermissionChecker` em `router.py` para `/contracts/upload/`, `/contracts/upload-fix/` e `/contracts/revoke/upload/` aceitando tanto a ação `add` quanto `edit` em `lending.document`.
  - **Frontend (`solutis-agile-frontend`)**:
    - Tratamento explícito para código de status HTTP 403 em `handleFileUploadError` (`useLendingDocuments.ts`), exibindo notificação com título "Acesso negado" e mensagem amigável sem expor exceções brutas.
  - **Testes Automatizados (TDD)**:
    - Adicionados testes unitários `test_regular_user_can_upload_signed_contract_when_pending`, `test_regular_user_can_upload_signed_revoke_when_pending`, `test_master_user_can_overwrite_contract_document` e `test_master_user_can_overwrite_revoke_document` em `test_document_master_permissions.py`.

## [2026-09-10] - Correção do Carregamento Infinito, Registro de Rotas TanStack e Persistência Dinâmica do Formulário FO-AD-01 (v2.18.4)
- **Descrição**: Solução completa para o problema de travamento e tela em branco/loading infinito ao acessar o Formulário de Análise e Decisão de Compras (`FO-AD-01`) no frontend (`solutis-agile-frontend`), registro das rotas faltantes no TanStack Router (`routeTree.gen.ts`), eliminação de bloqueios de renderização condicional e garantia da dinamização e persistência de todos os campos do formulário no banco de dados via endpoints proxy do `solutis_manager_back`.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routeTree.gen.ts`
  - `solutis-agile-frontend/src/routes/_dashboard/purchase-processes/$id.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/purchase-processes/new/index.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/process-form.tsx`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessForm.ts`
  - `solutis_procurement/src/supplier/models/__init__.py`
  - `solutis_procurement/conftest.py`
  - `solutis_procurement/config/settings.py`
  - `solutis_procurement/pytest.ini`
  - `solutis_procurement/pyproject.toml`
  - `solutis_procurement/src/supplier/tests/conftest.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Correção da Resolução de Rotas no TanStack Router (`routeTree.gen.ts`)**:
    - As rotas `DashboardPurchaseProcessesIndexRoute`, `DashboardPurchaseProcessesNewIndexRoute`, `DashboardPurchaseProcessesIdRoute`, e as rotas correspondentes de `asset-evaluations` foram adicionadas a `FileRoutesByFullPath`, `FileRoutesByTo`, `FileRoutesById`, `FileRouteTypes` (`fullPaths`, `to`, `id`) e `FileRoutesByPath` dentro de `declare module '@tanstack/react-router'`.
    - Isso eliminou a falha do TanStack Router em resolver as rotas filhas sob `/_dashboard`, que causava `<Outlet />` não renderizado ou travado em pending.
  - **Resiliência no Roteamento de Criação (`routes/_dashboard/purchase-processes/$id.tsx`)**:
    - Implementada checagem explícita para `id === 'new'`, repassando `undefined` ao `ProcessForm` para garantir que mesmo navegações sem trailing slash que coincidam com o wildcard `$id` inicializem imediatamente no modo de criação sem tentar buscar dados de ID inexistente.
  - **Remoção do Bloqueio de Carregamento e Interface Fluida (`process-form.tsx`)**:
    - Substituído o retorno estático antecipado `if (isLoadingProcess) return <Paper>...` por um `LoadingOverlay` do Mantine envolvendo o container relativo.
    - O formulário agora é renderizado imediatamente em tela com sua estrutura completa (cabeçalho, 5 abas, botões de ação e rodapé), preenchendo os dados reativamente assim que carregados.
    - Erros de carregamento na edição não ocultam mais o formulário, exibindo um `Alert` não bloqueante com ações de retorno.
  - **Dinamização e Persistência Completa de Todos os Campos**:
    - Todos os campos das 5 abas (Identificação, Cotação/Mapa Comparativo de Fornecedores, Detalhamento de Itens, Decisão & Aprovação Executiva, Avaliação Pós-Compra) estão conectados a métodos de atualização reativos no estado do hook `usePurchaseProcessForm`.
    - Persistência garantida via proxy do `solutis_manager_back` (`/api/v1/proxy/procurement/v1/purchase-processes/` para `POST` e `PUT`, e `/decision/` para aprovações formais).
  - **Otimização e Estabilização dos Testes Backend (`solutis_procurement`)**:
    - Exportação integral dos modelos em `src/supplier/models/__init__.py`.
    - Forçamento de `USE_SQLITE="true"` e `TESTING="true"` no `conftest.py` raiz e `config/settings.py` para evitar conexões externas ao MySQL Docker e garantir suíte de testes rápida e sem congelamento.

## [2026-09-09] - Dinamização e Persistência Completa do Fluxo de Aprovações (FO-PAT-02) (v2.7.10 / v1.26.9)
- **Descrição**: Substituição do fluxo de aprovação estático na seção "8. Validação & Aprovação Formal" do formulário de Avaliação Técnica e Baixa Patrimonial (`FO-PAT-02`). Todos os campos e pareceres foram dinamizados e conectados ao ciclo de vida do formulário (`react-hook-form` via `<Controller>`), persistindo no banco de dados via endpoints do `solutis_manager_back` (`POST /`, `PATCH /{id}/` e `POST /{id}/approve/`). Foi criada nova migration Alembic adicionando `reviewer_name` para suportar o Gestor Patrimonial, correção de coerção e tipagem de datas nos componentes `DateInput` do frontend, cobertura completa de testes unitários/integração e deploy remoto realizado com sucesso no servidor Solutis (`172.21.3.225`).
- **Arquivos afetados**:
  - `solutis-agile-frontend/package.json`
  - `solutis_manager_back/pyproject.toml`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/approvals-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/asset-management-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/document-control-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/identification-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/evaluation-form.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-09_234500_add_reviewer_name_to_asset_evaluation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Frontend Mantine UI & React Hook Form (`approvals-section.tsx`)**:
    - Cabeçalho estruturado com badge numérico `8`, título `Validação & Aprovação Formal` e subtítulo `Pareceres e assinaturas dos responsáveis pelo processo de avaliação e baixa`.
    - Três cards de assinatura interativos e dinâmicos:
      - *Card 1 (Avaliador Técnico)*: Input `evaluator_name` e `evaluation_date` (`DateInput` com seletor de calendário e formato `DD/MM/YYYY`).
      - *Card 2 (Gestão Patrimonial)*: Input `reviewer_name` e `reviewed_by_date` (`DateInput`).
      - *Card 3 (Aprovação Final)*: Input `approver_name` e `approval_date` (`DateInput`).
    - Parecer formal e status:
      - `Select` reativo de status (`Rascunho`, `Pendente`, `Em Análise`, `Aprovado`, `Rejeitado`, `Baixado`).
      - `Textarea` para `approval_comments` (Parecer / Justificativa da Aprovação ou Ressalvas).
      - Modal de confirmação integrada com o botão `Efetivar Aprovação e Baixa Formal` acionando a mutação `approveMutation` (`POST /api/v1/asset-evaluations/{id}/approve/`).
    - Totalmente conectado a `useAssetEvaluationForm` com persistência em draft no `localStorage`.
  - **Backend (`solutis_manager_back`)**:
    - Adicionada coluna `reviewer_name: Mapped[str | None]` em `AssetTechnicalEvaluationModel`.
    - Migration Alembic `e9f0a1b2c304` (`2026-09-09_234500_add_reviewer_name_to_asset_evaluation.py`) revisando `d8e9f0a1b203`.
    - Schemas Pydantic (`AssetEvaluationBaseSchema`, `AssetEvaluationUpdateSchema`, `AssetEvaluationOutSchema`) atualizados com `reviewer_name`, `approver_name`, `approval_date` e `approval_comments`, além de tratamento de data vazia em `coerce_empty_dates`.
    - `service.py`: Persistência e sincronização de todos os dados de aprovação nas operações de criação, atualização e aprovação formal.
  - **Cobertura de Testes Automatizados (TDD)**:
    - Adicionado teste `test_approvals_section_persistence` no `test_asset_evaluation.py` cobrindo POST, GET e PATCH dos dados da seção 8, atingindo 100% de sucesso (17 testes passando).

## [2026-09-09] - Alinhamento e Persistência Completa da Seção '7. Gestão patrimonial' (FO-PAT-02)
- **Descrição**: Criação e adequação visual e funcional da seção "7. Gestão patrimonial" (Registro da baixa em sistema) do formulário de Avaliação Técnica e Baixa Patrimonial (`FO-PAT-02`), reproduzindo com fidelidade estrita a referência visual com badge numérico `7` em card Mantine UI. Todos os campos foram tornados dinâmicos e persistidos no banco de dados através dos endpoints do `solutis_manager_back`, integrados ao ciclo de vida do `react-hook-form` via `<Controller>` com suporte a draft em `localStorage` e nova migration Alembic.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/asset-evaluations/form/asset-management-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/evaluation-form.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/approvals-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-09_230000_add_asset_management_write_off_fields_to_asset_evaluation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Frontend Mantine UI & React Hook Form (`asset-management-section.tsx`)**:
    - Cabeçalho estruturado com badge numérico estilizado `7` (fundo suave azul com borda fina), título semântico `Gestão patrimonial` e subtítulo descritivo `Registro da baixa em sistema`, exibindo também o badge de aprovação formal quando o ativo já estiver aprovado/baixado.
    - Grid responsivo de campos conforme a referência visual:
      - *Linha 1*: `Data da baixa` (`DateInput` com seletor de calendário, formato `DD/MM/YYYY`, placeholder `dd/mm/aaaa`, ocupando 4 colunas) e `Motivo da baixa em sistema` (`TextInput` ocupando 8 colunas).
      - *Linha 2*: `Local das peças reaproveitadas` (`TextInput` ocupando 4 colunas).
      - *Linha 3*: `Destino final do resíduo` (`TextInput` ocupando 12 colunas / largura total).
      - *Linha 4*: `Observações` (`Textarea` expansível ocupando a largura total).
    - Conexão de todos os campos ao formulário via `<Controller>`, salvamento automático no rascunho de navegador (`localStorage`) e envio automático nas mutações de criação/edição.
    - Ajuste no `evaluation-form.tsx` para renderizar a seção `AssetManagementSection` na posição 7 do formulário FO-PAT-02, mantendo a seção de assinaturas digitais (`ApprovalsSection`) na sequência.
  - **Backend (`solutis_manager_back`)**:
    - Modelo `AssetTechnicalEvaluationModel` expandido com as colunas: `write_off_date` (DateTime), `write_off_reason` (String 255), `reused_parts_location` (String 255), `waste_final_destination` (String 255) e `write_off_notes` (Text).
    - Criada migration Alembic `d8e9f0a1b203` (`2026-09-09_230000_add_asset_management_write_off_fields_to_asset_evaluation.py`) revisando `c7d8e9f0a102`.
    - Schemas Pydantic (`AssetEvaluationBaseSchema`, `AssetEvaluationUpdateSchema`, `AssetEvaluationOutSchema`) atualizados com os novos campos e conversão automática de strings vazias de datas.
    - `service.py`: Mapeamento, persistência e serialização dos 5 novos campos em `create_evaluation`, `update_evaluation` e `_serialize_evaluation`.
  - **Cobertura de Testes Automatizados (TDD)**:
    - Adicionado teste `test_asset_management_section_persistence` cobrindo POST, GET e PATCH dos 5 novos campos da seção de gestão patrimonial com 100% de sucesso na suíte (`16 passed in 12.52s`).

## [2026-09-09] - Alinhamento e Persistência Completa da Seção '5. Avaliação financeira' (FO-PAT-02)
- **Descrição**: Adequação visual e funcional da seção "5. Avaliação financeira" do formulário de Avaliação Técnica e Baixa Patrimonial (`FO-PAT-02`), reproduzindo com fidelidade a referência visual em grid de 3 colunas com badge numérico `5`. Todos os campos foram tornados dinâmicos e persistidos no banco de dados através dos endpoints do `solutis_manager_back`, integrados ao ciclo de vida do `react-hook-form` via `<Controller>` com cálculo reativo da economia estimada pelo reaproveitamento e nova migration Alembic.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/technical-evaluation-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-09_223000_add_financial_fields_to_asset_evaluation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Frontend Mantine UI & React Hook Form (`financial-section.tsx`)**:
    - Cabeçalho reestruturado com badge numérico estilizado `5` (fundo suave azul com borda fina), título semântico `Avaliação financeira` e subtítulo descritivo `Impacto contábil e econômico da decisão`.
    - Grid responsivo contemplando todos os campos da referência:
      - *Linha 1*: `Valor de aquisição` (`NumberInput` formatado em moeda BRL com prefixo `R$ `), `Valor contábil líquido` (`NumberInput` formatado em BRL com prefixo `R$ `) e `Tempo de utilização` (`TextInput` com placeholder `Ex.: 3 anos e 4 meses`).
      - *Linha 2*: `Vida útil prevista` (`TextInput` com placeholder `Ex.: 5 anos`, ocupando 1 coluna) e `Economia estimada pelo reaproveitamento` (`TextInput` somente leitura ocupando 2 colunas com valor formatado `R$ 0,00` e helper text inferior `Calculado automaticamente: valor contábil líquido × % de reaproveitamento (item 4 — ESG & controle de peso).`).
      - *Linha 3*: `Justificativa técnica da decisão` (`Textarea` ocupando a largura total).
    - Todos os inputs conectados via `<Controller>` com suporte a draft em `localStorage` e submissão à API.
    - Desvinculado o `setValue('justification')` no `technical-evaluation-section.tsx` garantindo independência entre o Parecer Técnico (Seção 2) e a Justificativa da Decisão (Seção 5).
  - **Backend (`solutis_manager_back`)**:
    - Modelo `AssetTechnicalEvaluationModel` expandido com as colunas: `usage_time` (String 100) e `expected_lifespan` (String 100).
    - Criada migration Alembic `c7d8e9f0a102` (`2026-09-09_223000_add_financial_fields_to_asset_evaluation.py`) revisando `f9a2b3c4d506`.
    - Schemas Pydantic (`AssetEvaluationBaseSchema`, `AssetEvaluationUpdateSchema`, `AssetEvaluationOutSchema`) atualizados com os novos campos e cálculo reativo de economia.
    - `service.py`: Persistência e serialização dos novos campos e proteção contra sobreposição indevida entre `justification` e `technical_opinion`.
  - **Cobertura de Testes Automatizados (TDD)**:
    - Adicionado teste `test_financial_evaluation_section_persistence` cobrindo POST, GET e PATCH dos campos da seção com 100% de aprovação na suíte (`15 passed in 11.65s`).

## [2026-09-09] - Alinhamento e Persistência Completa da Seção '4. ESG & controle de peso' (FO-PAT-02)
- **Descrição**: Adequação visual e funcional da seção "4. ESG & controle de peso" do formulário de Avaliação Técnica e Baixa Patrimonial (`FO-PAT-02`), reproduzindo com fidelidade a referência visual em grid de 3 colunas e 3 linhas com badge numérico `4`. Todos os 9 campos foram tornados dinâmicos e persistidos no banco de dados através dos endpoints do `solutis_manager_back`, integrados ao ciclo de vida do `react-hook-form` via `<Controller>` com cálculo reativo do percentual de reaproveitamento e nova migration Alembic.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/asset-evaluations/form/esg-weight-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-09_220000_add_esg_destination_fields_to_asset_evaluation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Frontend Mantine UI & React Hook Form (`esg-weight-section.tsx`)**:
    - Cabeçalho reestruturado com badge numérico estilizado `4` (fundo suave azul com borda fina), título semântico `ESG & controle de peso` e subtítulo descritivo `Obrigatório — rastreabilidade ambiental da destinação`.
    - Grid responsivo de 3 colunas por 3 linhas contemplando todos os 9 campos da referência:
      - *Linha 1*: `Peso bruto do ativo (kg) *` (asterisco vermelho com validação positiva), `Peso total reaproveitado (kg)` e `Peso total descartado (kg)`.
      - *Linha 2*: `Peso enviado para reciclagem (kg)`, `Percentual de reaproveitamento` (campo somente leitura em fonte mono/bold sincronizado reativamente com o cálculo de massa) e `Empresa responsável pela destinação`.
      - *Linha 3*: `CNPJ` (com placeholder `00.000.000/0000-00` e tipografia mono), `Nº certificado de destinação final` e `Manifesto de transporte de resíduos`.
    - Todos os inputs de digitação conectados ao formulário via `<Controller>`, garantindo detecção de alterações (`isDirty`), salvamento automático em rascunho de `localStorage` e submissão aos endpoints REST.
  - **Backend (`solutis_manager_back`)**:
    - Modelo `AssetTechnicalEvaluationModel` expandido com as colunas: `destination_company` (String 200), `destination_cnpj` (String 30), `destination_certificate` (String 100) e `waste_manifest` (String 100).
    - Criada migration Alembic `f9a2b3c4d506` (`2026-09-09_220000_add_esg_destination_fields_to_asset_evaluation.py`) revisando `e8f3a1b9c205`.
    - Schemas Pydantic (`AssetEvaluationBaseSchema`, `AssetEvaluationUpdateSchema`, `AssetEvaluationOutSchema`) atualizados para incluir os novos campos de destinação e conformidade.
    - `service.py`: Mapeamento e persistência completa em `create_evaluation`, `update_evaluation` e serialização no `_serialize_evaluation`.
  - **Cobertura de Testes Automatizados (TDD)**:
    - Adicionado teste `test_esg_weight_section_persistence` cobrindo POST, GET e PATCH dos 9 campos com recálculo do percentual de reaproveitamento.
    - 100% de sucesso na suíte pytest de avaliações técnicas (`14 passed in 11.10s`).

## [2026-09-09] - Dinamismo e Persistência Completa da Seção '2. Avaliação Técnica & Diagnóstico' (FO-PAT-02)
- **Descrição**: Refatoração da seção "2. Avaliação Técnica & Diagnóstico" do formulário de Avaliação Técnica de Ativos (`FO-PAT-02`) eliminando qualquer comportamento estático e integrando os campos diretamente ao ciclo de vida do `react-hook-form` via `<Controller>`. Adicionada persistência e sincronização de `classification`, `feasibility`, `destination` (múltiplas opções) e `technical_opinion`/`justification` no backend `solutis_manager_back` com suíte de testes unitários automatizados (TDD).
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/asset-evaluations/form/technical-evaluation-section.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Frontend Mantine UI & React Hook Form (`technical-evaluation-section.tsx`)**:
    - Todos os 4 blocos da seção integrados com `<Controller>` do `react-hook-form`:
      - *Classificação do Estado Geral \**: `Radio.Group` dinâmico com 5 opções semânticas (`Excelente`, `Bom`, `Regular`, `Ruim`, `Irrecuperável`).
      - *Viabilidade de Recuperação \*: `Radio.Group` dinâmico com 4 opções (`Alta`, `Média`, `Baixa`, `Inviável`).
      - *Destino Recomendado \*: Seleção múltipla com 8 opções em grid responsivo (`Reparo`, `Reutilização`, `Aproveitamento parcial`, `Reaproveitamento interno`, `Reciclagem`, `Descarte`, `Venda`, `Doação`) integrado como array via `field.onChange`.
      - *Parecer Técnico / Diagnóstico de Ocorrência*: `Textarea` dinâmico com sincronização bidirecional entre `technical_opinion` e `justification`.
  - **Hook do Formulário (`useAssetEvaluationForm.ts`)**:
    - Fallback recíproco na recuperação de dados existentes para `technical_opinion` e `justification`.
    - Garantia de repasse sincronizado de `technical_opinion` e `justification` no payload enviado aos endpoints de criação e edição.
  - **Backend (`solutis_manager_back`)**:
    - `service.py`: Tratamento transparente nos métodos `create_evaluation` e `update_evaluation` para sincronizar `technical_opinion` e `justification` sempre que um deles for fornecido, garantindo persistência sem perda de dados independentemente do consumidor.
  - **Cobertura de Testes (TDD)**:
    - Adicionado teste `test_technical_evaluation_section_persistence` cobrindo POST, GET e PATCH de classificação, viabilidade, destinos múltiplos e parecer técnico com 100% de sucesso na suíte pytest (13 testes aprovados).
    - Código validado e formatado com `ruff`.

## [2026-09-09] - Adaptação e Persistência Completa da Seção '1. Identificação do Ativo' (FO-PAT-02)
- **Descrição**: Alinhamento do bloco de "1. Identificação do Ativo" do formulário de Avaliação Técnica de Ativos (`FO-PAT-02`) com o modelo original de referência (`handoff/frontend/index.html`), mantendo o design system moderno (Mantine UI 8) com suporte total a dark/light mode. Todos os campos foram tornados dinâmicos e persistidos no banco de dados através dos endpoints de `solutis_manager_back`.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/identification-section.tsx`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-09_210000_add_identification_fields_to_asset_evaluation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Identificação do Ativo no Frontend (`identification-section.tsx`)**:
    - Reestruturação em grid responsivo de 3 colunas adotando componentes nativos Mantine (`TextInput`, `Select`, `DateInput`, `Radio.Group`, `Textarea`) estilizados com tema escuro/claro.
    - Todos os 13 campos do modelo de referência integrados dinamicamente via `react-hook-form`:
      - *Vincular a um Ativo Cadastrado (Opcional)*: `Select` com busca e preenchimento automático.
      - *Tipo de Ativo \*: `Select` com 12 opções (Notebook, Desktop, Servidor, etc.).
      - *Unidade / Filial*: `TextInput`.
      - *Data da Avaliação \*: `DateInput` (DD/MM/YYYY) com ícone de calendário.
      - *Nº Patrimônio (Tombo) \*: `TextInput`.
      - *Número de Série*: `TextInput`.
      - *Centro de Custo*: `TextInput`.
      - *Fabricante*: `TextInput` (mantém sincronismo com `brand_model`).
      - *Modelo*: `TextInput` (mantém sincronismo com `brand_model`).
      - *Localização Atual do Ativo*: `TextInput`.
      - *Responsável pela Avaliação Inicial*: `TextInput` (`evaluator_name`).
      - *Em Garantia?*: `Radio.Group` (`Sim` / `Não`, persistido como booleano).
      - *Validade da Garantia*: `DateInput` (DD/MM/YYYY).
      - *Descrição Complementar do Ativo*: `Textarea` (`asset_description`).
  - **Campos e Migração no Backend (`solutis_manager_back`)**:
    - Modelo `AssetTechnicalEvaluationModel` expandido com colunas: `manufacturer` (String 150), `model` (String 150), `current_location` (String 150), `is_under_warranty` (Boolean), `warranty_expiry_date` (DateTime), `asset_description` (Text).
    - Migration Alembic `e8f3a1b9c205` gerada com script seguro de upgrade e downgrade.
    - Schemas Pydantic (`AssetEvaluationBaseSchema`, `AssetEvaluationUpdateSchema`, `AssetEvaluationOutSchema`) atualizados com todos os campos novos e validação/coerção de datas para aceitar strings vazias como `None`.
    - `service.py`: Tratamento de sincronismo transparente entre `manufacturer`/`model` e a coluna histórica `brand_model` para retrocompatibilidade.
  - **Qualidade e Cobertura TDD**:
    - Adicionado teste `test_asset_identification_fields_persistence` cobrindo POST, GET, PATCH e coerção de datas.
    - 100% de aprovação na suíte de testes (`12 passed in 10.20s`).
    - Linter e formatador `ruff` executados sem pendências.

## [2026-09-08] - Implementação dos Blocos 'Sobre este formulário' e 'Controle do documento' (FO-PAT-02)
- **Descrição**: Implementação dos componentes de governança e controle documental do formulário de avaliação técnica de ativos (FO-PAT-02) no frontend Mantine e persistência dinâmica completa dos metadados de vigência e responsáveis no backend (`solutis_manager_back`), garantindo que nenhum campo seja estático.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/asset-evaluations/form/about-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/document-control-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/evaluation-form.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-08_233000_add_document_control_to_asset_evaluation.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Componente 'Sobre este formulário' (`about-section.tsx`)**: Card institucional contendo a descrição literal de Finalidade, Escopo e Critérios de decisão do FO-PAT-02.
  - **Componente 'Controle do documento' (`document-control-section.tsx`)**: Grid responsivo com campos dinâmicos integrados ao `react-hook-form`:
    - `Data início` e `Data final`: `DateInput` (Mantine Dates com formato DD/MM/YYYY e ícone de calendário).
    - `Classificação`: `Select` com opções dinâmicas (`● USO INTERNO`, `● CONFIDENCIAL`, `● RESTRITO`, `● PÚBLICO`) com estilo de badge/pill.
    - `Elaborado por` (Área de Patrimônio e TI), `Revisado por` (Gestão Patrimonial) e `Aprovado por` (Gestão da Área Administrativa) acompanhados de seus respectivos inputs de data `DateInput`.
  - **Persistência Completa no Backend (`solutis_manager_back`)**:
    - Modelo `AssetTechnicalEvaluationModel` atualizado com as colunas `document_start_date`, `document_end_date`, `document_classification`, `elaborated_by_date`, `reviewed_by_date` e `approved_by_date`.
    - Migration Alembic `d5e2f9a1b044` gerada e validada.
    - Schemas Pydantic (`AssetEvaluationBaseSchema`, `AssetEvaluationUpdateSchema`, `AssetEvaluationOutSchema`) atualizados com coercer para strings vazias em datas opcionais.
    - `service.py` atualizado para persistir, serializar e atualizar todos os metadados via endpoints REST `/api/v1/asset-evaluations/`.
  - **Cobertura de Testes (TDD)**: Teste `test_document_control_metadata_persistence` adicionado cobrindo POST, GET, PATCH e coerção de datas com 100% de sucesso na suíte pytest.


## [2026-09-07] - Remoção do Termo 'Unificado' e Desativação Temporária do Acesso ao Solutis Flow (v2.7.9)
- **Descrição**: Ajuste visual do título da tela de login para apenas "Login" (removendo "Unificado") e desativação temporária do botão e card de acesso ao Solutis Flow / TaskView na seleção de produtos com indicador "Em breve".
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis-agile-frontend` atualizado de `2.7.8` para `2.7.9`.
  - **Título da Tela de Login (`login/index.tsx`)**: O título do formulário foi simplificado de `Login Unificado` para `Login`.
  - **Botão e Card Solutis Flow / TaskView (`login/index.tsx`)**: O botão de ação foi desabilitado (`disabled`), o clique no card foi desativado (`cursor: not-allowed`, opacidade 70%) e foi adicionado o badge `Em breve` indicando a indisponibilidade temporária.

## [2026-09-07] - Atualização de Texto do Card Solutis Flow na Tela de Login (v2.7.8)
- **Descrição**: Substituição do texto "Eventos SSE & Notificações em Tempo Real" por "Acompanhamento em Tempo Real" no card do produto Solutis Flow na tela de login unificada.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis-agile-frontend` atualizado de `2.7.7` para `2.7.8`.
  - **Ajuste de Copy (`login/index.tsx`)**: O segundo benefício/funcionalidade listado no card de seleção do Solutis Flow agora exibe "Acompanhamento em Tempo Real".

## [2026-09-07] - Harmonização de Componentes e Tema Escuro em Avaliações e Processos de Compra
- **Descrição**: Correção da adaptação de tema escuro nos três componentes sinalizados: banner de Conformidade e Rastreabilidade e cards de pesagem ESG em Avaliações Técnicas, toolbar de filtros do Dashboard Executivo de Compras, e cabeçalho/barra de busca da tabela de Processos de Compra.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/asset-evaluations/executive-dashboard.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/executive-dashboard.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/process-table.tsx`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis-agile-frontend` atualizado de `2.7.6` para `2.7.7`.
  - **Banner de Conformidade e Cards de Balanço ESG (`executive-dashboard.tsx`)**: Substituídos fundos estáticos claros (`var(--mantine-color-gray-0)`, `teal-0`, `blue-0`, `red-0`) por `light-dark(...)` com transparências e contrastes ajustados para o tema escuro (`var(--mantine-color-dark-6)` e bordas em `dark-4`).
  - **Toolbar de Filtros do Dashboard de Compras (`executive-dashboard.tsx`)**: Adicionado fundo dinâmico `light-dark(var(--mantine-color-gray-0), var(--mantine-color-dark-6))` e bordas suaves no componente `<Paper>`, eliminando a barra branca no tema escuro.
  - **Barra de Busca e Tabela de Processos de Compra (`process-table.tsx`)**: Aplicado `light-dark(...)` na barra de busca superior e garantida a estilização do cabeçalho da tabela `<Table.Thead>` compatível com dark mode para rebuild na versão 2.7.7.

## [2026-09-07] - Diagnóstico e Correção de Erro 500 em Avaliações Técnicas (`asset-evaluations` e `metrics`)
- **Descrição**: Investigação e resolução de erro 500 retornado pelas rotas `/api/v1/asset-evaluations/` e `/api/v1/asset-evaluations/metrics/` no backend `solutis_manager_back`.
- **Arquivos afetados**:
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/router.py`
  - `solutis_manager_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versão**: `solutis_manager_back` atualizado de `1.26.7` para `1.26.8`.
  - **Correção de Mapeamento SQLAlchemy (`models.py`)**: Ajustado o relacionamento `asset = relationship("src.asset.models.AssetModel", viewonly=True)` para `relationship("AssetModel", viewonly=True)` no modelo `AssetTechnicalEvaluationModel`, eliminando falha de resolução declarativa de mappers durante a inicialização do SQLAlchemy.
  - **Resiliência e Logging Estruturado (`router.py`)**: Adicionados blocos `try/except/finally` nos endpoints `/` e `/metrics/` garantindo o fechamento imediato da sessão de banco (`db_session.close()`) e o registro estruturado de exceções via `logger.error` no Loguru.
  - **Aplicação e Normalização de Migration no Banco de Produção**: Executada a criação das tabelas e índices da migration `2026-09-05_200000_add_asset_evaluation_tables.py` (`a1e4c02f09b1`) no banco `db_adm` (`asset_technical_evaluation`, `asset_catalog_component`, `asset_evaluation_component` e `asset_evaluation_attachment`) e carga dos 17 componentes padrão do catálogo, restabelecendo o retorno 200 OK nos endpoints `/api/v1/asset-evaluations/` e `/metrics/`.

- **Descrição**: Criação de uma skill dedicada (`log-investigator`) com tool executável (`extract_logs.py`) para extração, filtragem, agrupamento e diagnóstico analítico de erros a partir das pastas de logs locais de cada microsserviço e dos containers Docker (localmente ou remotamente via SSH no servidor de produção `Solutis` - `172.21.3.225`).
- **Arquivos afetados**:
  - `.agents/skills/log-investigator/SKILL.md`
  - `.agents/skills/log-investigator/scripts/extract_logs.py`
  - `.agents/skills/log-investigator/scripts/__init__.py`
  - `.agents/skills/log-investigator/tests/test_extract_logs.py`
  - `.agents/skills/log-investigator/tests/__init__.py`
  - `.agents/AGENTS.md`
  - `.spec/project-overview.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Tool Executável (`extract_logs.py`)**:
    - Suporte à extração das pastas de logs de todos os microsserviços (`solutis_manager_back`, `solutis_procurement`, `solutis_report`, `solutis-sync`, `solutis_flow_back`).
    - Agrupamento inteligente de **Tracebacks multilinhas completos** de erros e exceções Python sem quebra da pilha.
    - Extração de logs de containers Docker locais e remotos via `docker logs`.
    - **Acesso Remoto Seguro**: Suporte a `--remote` conectando via SSH no servidor `Solutis`, com mascaramento rigoroso de senhas e diagnóstico amigável de conexão à VPN corporativa.
    - **Diagnóstico e Resumo Analítico (`--summary` / `--errors-only`)**: Apresenta total de erros, alertas, distribuição por serviço e as exceções mais frequentes com contadores.
    - Saída em modo texto formatado e JSON estruturado (`--json`).
  - **Skill de Agente (`SKILL.md`)**:
    - Guia prático com comandos consolidados para investigação rápida de erros, filtro por serviço, busca de palavras-chave e inspeção remota.
  - **Regras do Workspace (`AGENTS.md`)**:
    - Adicionada a diretriz 7 tornando padrão o uso da skill `log-investigator` para diagnóstico de incidentes e erros no ecossistema.
  - **Suíte de Testes Automatizados (TDD)**:
    - Testes unitários cobrindo parsing (Loguru, Uvicorn, ISO), agrupamento de tracebacks, filtros, diagnóstico analítico, mascaramento de senhas e mocks de SSH e Docker.

## [2026-09-07] - Correção do Header e Cores da Tabela de Análise e Decisão de Compras no Tema Escuro
- **Descrição**: Correção da cor de fundo do cabeçalho (`<Table.Thead>`) e paginação da tabela de processos de compra (`process-table.tsx`), assim como tabelas dos formulários do módulo de Análise e Decisão de Compras (`tab-decision-approval.tsx`, `tab-items-detail.tsx` e `tab-suppliers-quote.tsx`), substituindo valores estáticos em tons claros (`var(--mantine-color-gray-0)`) pela função de tema dinâmica `light-dark(...)` do Mantine.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/purchase-processes/process-table.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-decision-approval.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-items-detail.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-suppliers-quote.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Tabela de Processos de Compra (`process-table.tsx`)**: O cabeçalho da listagem principal agora adota `light-dark(var(--mantine-color-gray-0), var(--mantine-color-dark-6))`, eliminando a faixa branca no modo escuro e garantindo perfeita legibilidade dos títulos das colunas ("Data", "Objeto da Contratação", "Categoria", etc.). A barra de paginação inferior também foi ajustada para respeitar o tema com borda e fundo escuros harmoniosos.
  - **Formulários e Tabelas de Cotação e Decisão**: Cabeçalhos e rodapés de tabelas de propostas, detalhamento de itens e matriz de decisão ajustados para respeitar a alternância claro/escuro com destaque visual para o menor custo/fornecedor recomendado sem quebrar o contraste em dark mode.

## [2026-09-07] - Correção dos Fixtures de Testes de Avaliação Técnica e Scripts Vitest no Frontend
- **Descrição**: Correção de colisão de integridade (`UNIQUE constraint failed: asset_status.id`) nos testes de avaliação técnica no backend SQLite em memória e adição dos scripts de execução do Vitest (`test`, `test:run`, `test:watch`) no frontend `solutis-agile-frontend`.
- **Arquivos afetados**:
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_manager_back`)**: Fixture `sample_asset` ajustado para reutilizar entidades persistidas/gerenciadas da sessão SQLAlchemy (`AssetTypeModel` e `AssetStatusModel`) em vez de anexar instâncias desanexadas do `db.merge()`, prevenindo duplicações em `asset_status` nos testes unitários e de integração.
  - **Frontend (`solutis-agile-frontend`)**: Adicionados `"test": "vitest run"`, `"test:run": "vitest run"` e `"test:watch": "vitest"` aos scripts do `package.json`, padronizando os comandos de teste da interface.

## [2026-09-07] - Deploy Remoto em Produção (Host Solutis - 172.21.3.225)
- **Descrição**: Execução com sucesso do deploy remoto automatizado para os microsserviços e frontends com novas alterações.
- **Serviços Atualizados e Implantados**:
  - `solutis-agile-frontend` (v2.7.6): Rebuild completo da imagem Docker de produção e recriação do container `solutis-agile-frontend-prod`.
  - `solutis_manager_back` (v2.16.5): Rebuild da imagem Docker com `uv sync`, aplicação de migrations Alembic e recriação do container `solutis-manager-back-prod`.
  - `solutis-procurement` (v2.18.3) e `solutis-report` (v1.3.2): Sem alterações pendentes de deploy (mantidos estáveis).
- **Status da Execução**: Sucesso (Exit code 0). Todos os containers em execução saudável.

## [2026-09-07] - Feature Flag para Autenticação SSO (Microsoft Entra ID) com Default False
- **Descrição**: Configuração da integração de Single Sign-On (SSO) corporativo com Microsoft Entra ID (Azure AD) como uma Feature Flag desabilitada por padrão (`ENABLE_SSO=false` / `VITE_ENABLE_SSO=false`), mantendo em exibição padrão apenas o formulário de Login Unificado (usuário e senha com suporte a múltiplos produtos Agile e Flow).
- **Arquivos afetados**:
  - `solutis_manager_back/pyproject.toml`
  - `solutis-agile-frontend/package.json`
  - `solutis_manager_back/alembic/versions/2026-09-07_123000_add_user_azure_oid.py`
  - `solutis_manager_back/src/config.py`
  - `solutis_manager_back/src/auth/router.py`
  - `solutis_manager_back/src/tests/test_azure_auth.py`
  - `solutis-agile-frontend/src/constants/env.ts`
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/src/routes/auth/callback/azure.tsx`
  - `.spec/project-overview.md`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_manager_back`)**:
    - Adicionada configuração `ENABLE_SSO = os.getenv("ENABLE_SSO", "false").lower() in ("true", "1", "t")`.
    - Bloqueio dos endpoints `/auth/azure/url/` e `/auth/azure/callback/` com HTTP 403 Forbidden caso a feature flag esteja desabilitada.
    - Suíte de testes `test_azure_auth.py` atualizada com cenários cobrindo o bloqueio por feature flag inativa e execução com patch de flag ativa.
  - **Frontend (`solutis-agile-frontend`)**:
    - Adicionada propriedade `enableSSO` em `ENVIRONMENT` (`src/constants/env.ts`), consumindo `VITE_ENABLE_SSO === 'true'`.
    - Tela de login (`src/routes/_auth/login/index.tsx`) atualizada para renderizar o botão "Entrar com conta Microsoft" e o divisor apenas quando `ENVIRONMENT.enableSSO` for `true`. Com o valor padrão `false`, apenas o formulário de login unificado (usuário e senha) é exibido diretamente.
    - Rota de callback (`src/routes/auth/callback/azure.tsx`) protegida para emitir notificação amigável e redirecionar para `/login` caso acessada com a flag desabilitada.

## [2026-09-07] - Correção de Erro 500 no Módulo de Avaliações Técnicas de Patrimônio
- **Descrição**: Correção de falhas de relacionamento ORM e tratamento de agregações nulas que causavam HTTP 500 ao acessar o submódulo de Avaliações Técnicas (`/asset-evaluations`).
- **Arquivos afetados**:
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/alembic/versions/2026-09-05_200000_add_asset_evaluation_tables.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/src/asset_evaluation/router.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Relacionamento ORM e Foreign Keys**: Ajustado o relacionamento `AssetTechnicalEvaluationModel.asset` para `viewonly=True` alinhando com a definição unidirecional em `AssetModel.evaluations` e corrigida a tabela de referência de chave estrangeira de `evaluator_id` e `approver_id` de `users.id` para `user.id`.
  - **Tratamento de Agregações Nulas (`get_metrics`)**: Protegida a extração de somatórios e médias agregadas (`func.sum` / `func.avg`) contra valores `None` retornados por bancos sem registros ou registros filtrados, evitando `TypeError: float() argument must be a string or a real number, not 'NoneType'`.
  - **Validação Segura de Filtros de Data**: Rota `GET /api/v1/asset-evaluations/` ajustada para tratar parâmetros de consulta de data vazios sem gerar erros de serialização/validação.
  - **Cobertura de Testes**: Adicionado teste unitário `test_get_metrics_empty_table` validando retorno íntegro do dashboard executivo com banco inicial/vazio.

## [2026-09-07] - Remoção do Código FO-PAT-02 na UI do Frontend
- **Descrição**: Remoção de todas as menções textuais ao código documental técnico "FO-PAT-02" na interface do `solutis-agile-frontend` (tela de login, dashboard principal, cabeçalhos de rotas de avaliação técnica, botões de ação, filtros de busca, painel executivo ESG e exportação de relatórios CSV), padronizando a nomenclatura para termos amigáveis como "Avaliações Técnicas", "Nova Avaliação Técnica" e "Avaliações Técnicas & Descarte".
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/dashboard/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/$id.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/new/index.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/executive-dashboard.tsx`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationList.ts`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Nomenclatura Amigável**: Substituição do prefixo `FO-PAT-02` por títulos e textos descritivos claros na navegação, cards e formulários.
  - **Exportação CSV**: Nome padrão do arquivo gerado atualizado para `avaliacoes-tecnicas-YYYY-MM-DD.csv`.

## [2026-09-07] - Remoção do Código FO-AD-01, Correção de Rotas e Breadcrumbs de Compras
- **Descrição**: Remoção de todas as menções textuais ao código documental "FO-AD-01" na interface do `solutis-agile-frontend`, correção do endpoint base da API no frontend (`/proxy/procurement/v1/purchase-processes`) para sanar o erro 404 nos endpoints de listagem e métricas do painel executivo, e ajuste no componente de histórico de navegação (`Breadcrumbs`) mapeando o segmento de rota `purchase-processes` para o módulo pai `"Compras"`.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/components/common/breadcrumbs.tsx`
  - `solutis-agile-frontend/src/services/api/purchase-process.ts`
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/purchase-processes/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/dashboard/index.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/print-view.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-identification.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-decision-approval.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/process-form.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/executive-dashboard.tsx`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessForm.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessList.ts`
  - `solutis_manager_back/src/tests/test_proxy_gateway.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Histórico de Navegação (Breadcrumbs)**: O segmento `purchase-processes` agora é mapeado para `"Compras"` (ex: `Painel / Compras` e `Painel / Compras / Novo`), refletindo o módulo correspondente em vez de exibir o nome cru da rota.
  - **Remoção de FO-AD-01**: Títulos, rótulos, botões, modais e descrições ajustados para utilizar nomes amigáveis ("Análise e Decisão de Compras", "Compras & Cotações", "Novo Processo de Compras") sem o código técnico.
  - **Correção de Rota Proxy (404)**: Ajustado `BASE_URL = '/proxy/procurement/v1/purchase-processes'` em `purchase-process.ts`, permitindo que o API Gateway intercepte e repasse com autorização e autenticação para o microsserviço `solutis_procurement`.

## [2026-09-07] - Implementação de Single Sign-On (SSO) com Microsoft Entra ID (Azure AD)
- **Descrição**: Implementação completa do fluxo de autenticação corporativa Single Sign-On (SSO) com Microsoft Entra ID (Azure AD) no backend `solutis_manager_back` e no frontend `solutis-agile-frontend`. Permite login direto com contas corporativas Microsoft 365, vinculação e auto-provisionamento com colaboradores cadastrados (`EmployeeModel`), geração de migration Alembic para a coluna `azure_oid`, suíte de testes unitários automatizados (TDD) e integração orgânica com a tela de login e seleção de produtos (Agile & Flow).
- **Arquivos afetados**:
  - `solutis_manager_back/src/config.py`
  - `solutis_manager_back/src/auth/models.py`
  - `solutis_manager_back/src/auth/schemas.py`
  - `solutis_manager_back/src/auth/azure_service.py`
  - `solutis_manager_back/src/auth/router.py`
  - `solutis_manager_back/alembic/versions/2026-09-07_123000_add_user_azure_oid.py`
  - `solutis_manager_back/src/tests/test_azure_auth.py`
  - `solutis-agile-frontend/src/constants/env.ts`
  - `solutis-agile-frontend/src/routes/auth/callback/azure.tsx`
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `.spec/project-overview.md`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_manager_back`)**:
    - Adicionada configuração de variáveis de ambiente para Azure (`AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`, `AZURE_REDIRECT_URI`, `AZURE_AUTO_PROVISION`, `AZURE_DEFAULT_GROUP_NAME`).
    - Adicionada coluna `azure_oid` única e indexada no modelo `UserModel` e nos serializers `UserSerializerSchema` e `UserListSerializerSchema`.
    - Migration Alembic `c4d1e8a2f301` (`add_user_azure_oid.py`) criada para suporte a banco relacional.
    - Implementado `AzureAuthService` com geração de URLs de autorização com CSRF state token, troca de código de autorização por tokens de acesso Microsoft via endpoint OAuth2 v2.0, recuperação de dados de perfil no Microsoft Graph (`/v1.0/me`) e resolução inteligente de usuários (busca por `azure_oid`, fallback para match de `email` com atualização de `azure_oid`, e auto-provisionamento automático associando o `EmployeeModel` e permissões padrão).
    - Endpoints `/auth/azure/url/` (GET) e `/auth/azure/callback/` (POST) criados no `auth_router`.
    - Suíte de testes unitários em `test_azure_auth.py` cobrindo cenários com mocks de API externa, credenciais ausentes, auto-provisionamento habilitado/desabilitado e matching de contas.
  - **Frontend (`solutis-agile-frontend`)**:
    - Constantes do Azure configuradas em `ENVIRONMENT` (`azureClientId`, `azureTenantId`, `azureRedirectUri`).
    - Botão "Entrar com conta Microsoft" estilizado com identidade visual corporativa (logo de 4 cores da Microsoft) e divisor sutil na tela de login unificado.
    - Nova rota de callback do TanStack Router `/auth/callback/azure` processando o código de autorização retornado pela Microsoft com loading screen visual rico, tratamento de erro seguro e direcionamento para a seleção de produtos ou dashboard.

## [2026-09-06] - Unificação do Login e Controle de Acesso a Produtos (Agile & Flow)
- **Descrição**: Unificação da autenticação dos sistemas Solutis Agile e Solutis Flow em uma única tela de login compartilhada no `solutis-agile-frontend`. Adição do controle de permissão por produto (`products`) nos modelos e schemas do `solutis_manager_back`, migração de banco de dados via Alembic, fluxo inteligente pós-login com tela de seleção de produto e redirecionamento automático com SSO token handoff para o `solutis-flow`.
- **Arquivos afetados**:
  - `solutis_manager_back/src/auth/models.py`
  - `solutis_manager_back/src/auth/schemas.py`
  - `solutis_manager_back/src/backends.py`
  - `solutis_manager_back/src/auth/service.py`
  - `solutis_manager_back/alembic/versions/2026-09-06_234000_add_user_products.py`
  - `solutis_manager_back/src/tests/test_auth.py`
  - `solutis-agile-frontend/src/constants/env.ts`
  - `solutis-agile-frontend/src/types/User.ts`
  - `solutis-agile-frontend/src/store/persisted/useProfileStore.ts`
  - `solutis-agile-frontend/src/routes/_auth/login/index.tsx`
  - `solutis-flow/src/hooks/useAuth.ts`
  - `solutis-flow/src/services/api.ts`
  - `solutis-flow/src/components/Login.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_manager_back`)**:
    - Adicionada coluna `products` (padrão `"agile,flow"`) e propriedade `products_list` no modelo `UserModel` com fallback automático para ambos os produtos caso o campo esteja nulo ou vazio.
    - Atualizados schemas `UserSerializerSchema`, `UserListSerializerSchema`, `NewUserSchema` e `UserUpdateSchema` para aceitar e expor a lista de produtos autorizados (`["agile", "flow"]`).
    - Atualizado `get_user_token` para incluir `products` no payload retornado no login e no refresh token.
    - Criada migration Alembic `b7d2e9f1a043` (`add_user_products`) executando `UPDATE user SET products = 'agile,flow' WHERE products IS NULL OR products = ''` para garantir que todos os usuários já existentes na base recebam ambos os produtos.
    - Atualizada a suíte de testes de autenticação em `test_auth.py` com teste dedicado (`test_existing_user_null_or_empty_products_defaults_to_both_products`).
  - **Frontend Principal (`solutis-agile-frontend`)**:
    - Tela de login unificada com visual premium: se o usuário possui acesso a ambos os produtos (`agile` e `flow`), exibe uma tela de seleção interativa com cards visuais ricos para Solutis Agile e Solutis Flow.
    - Se o usuário possui apenas um produto, redireciona diretamente sem intervenção.
    - Se o usuário não possui acesso a nenhum produto, exibe notificação amigável impedindo o acesso.
    - Repasse de sessão SSO seguro via parâmetros de URL codificados para o frontend do Flow.
  - **Frontend Flow (`solutis-flow`)**:
    - Receptor de SSO no hook `useAuth` processando `token` e `user` dos parâmetros de busca da URL com limpeza de URL via `window.history.replaceState`.
    - Consumo automático do `flowta_token` no cabeçalho `Authorization: Bearer <token>` nas requisições ao API Gateway.
    - Botão de redirecionamento para o Login Unificado na tela local de login e retorno ao login unificado no logout.

## [2026-09-06] - Atualização de Versões dos Serviços e Preparação para Deploy Remoto (FO-AD-01)
- **Descrição**: Incremento semântico das versões dos microsserviços e frontend afetados pela implementação do módulo FO-AD-01 (`solutis_procurement`, `solutis-agile-frontend` e `solutis_manager_back`), e preparação do fluxo de deploy remoto no host Solutis.
- **Arquivos afetados**:
  - `solutis_procurement/pyproject.toml`
  - `solutis-agile-frontend/package.json`
  - `solutis_manager_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versões**:
    - `solutis_procurement`: `2.18.2` ➡️ `2.18.3`
    - `solutis-agile-frontend`: `2.7.4` ➡️ `2.7.5`
    - `solutis_manager_back`: `1.26.4` ➡️ `1.26.5`
  - **Deploy**: Serviços sincronizados e preparados para execução do deploy remoto via SSH.

## [2026-09-06] - Implementação do Módulo de Análise e Decisão de Compras (FO-AD-01)
- **Descrição**: Integração completa do formulário e painel executivo de Análise e Decisão de Compras (FO-AD-01) baseado no `dev-package` ao módulo de Compras do ecossistema Solutis Agile. Implementação de modelo Django, schemas NinjaAPI, rotas REST e migration em `solutis_procurement`, roteamento no API Gateway `solutis_manager_back`, interface rica em React 19 + Mantine UI no `solutis-agile-frontend` e suíte de testes unitários automatizados (TDD).
- **Arquivos afetados**:
  - `solutis_procurement/src/supplier/models/purchase_process.py`
  - `solutis_procurement/src/supplier/models/__init__.py`
  - `solutis_procurement/src/api/v1/schemas/purchase_process.py`
  - `solutis_procurement/src/api/v1/routers/purchase_process.py`
  - `solutis_procurement/src/api/v1/api.py`
  - `solutis_procurement/src/supplier/migrations/0038_add_purchase_process.py`
  - `solutis_procurement/src/supplier/tests/test_purchase_process.py`
  - `solutis_manager_back/src/proxy/routes.py`
  - `solutis-agile-frontend/src/types/PurchaseProcess.ts`
  - `solutis-agile-frontend/src/services/api/purchase-process.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessCalculations.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessCalculations.test.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessList.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessForm.ts`
  - `solutis-agile-frontend/src/hooks/purchase-process/usePurchaseProcessMetrics.ts`
  - `solutis-agile-frontend/src/components/purchase-processes/executive-dashboard.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/process-table.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/print-view.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/process-form.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-identification.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-suppliers-quote.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-items-detail.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-decision-approval.tsx`
  - `solutis-agile-frontend/src/components/purchase-processes/form/tab-supplier-evaluation.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/purchase-processes/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/purchase-processes/new/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/purchase-processes/$id.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/dashboard/index.tsx`
  - `solutis-agile-frontend/src/routeTree.gen.ts`
  - `.spec/project-overview.md`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_procurement`)**:
    - Modelo `PurchaseProcess` com indexação de status, categoria, datas e payloads JSON para identificação, fornecedores, itens, decisão, aprovação e avaliação de fornecedores.
    - Endpoints NinjaAPI `/v1/purchase-processes/` (CRUD completo), `/v1/purchase-processes/metrics/` (KPIs consolidados de tickets, valor aprovado, economia identificada, aging e distribuições) e `/v1/purchase-processes/{id}/decision/` (decisão executiva).
    - Migration Django `0038_add_purchase_process.py`.
    - Testes unitários em `test_purchase_process.py` cobrindo cálculos de CTA, economia, índice geral de satisfação e endpoints REST.
  - **Auth Proxy Gateway (`solutis_manager_back`)**:
    - Configuração de rotas no `PROXY_ROUTES` encaminhando requisições `/v1/purchase-processes.*` para o microsserviço de procurement.
  - **Frontend (`solutis-agile-frontend`)**:
    - Painel Executivo com KPIs, gráficos de barra e tendência mensal SVG, fila de aging aguardando decisão e avaliação de desempenho.
    - Formulário FO-AD-01 modular em 5 abas (Identificação, Cotação de Fornecedores / Mapa Comparativo com cálculo de CTA em tempo real, Detalhamento dos Itens Cotados com matriz de preços, Decisão & Aprovação com os 15 motivos pré-definidos de exceção de cotação e justificativa automática, Avaliação do Fornecedor pós-compra com índice de satisfação e classificação de desempenho).
    - Suporte à impressão formatada em PDF do documento FO-AD-01.
    - Navegação integrada com novo link sob o card "Compras" na Dashboard Principal.

## [2026-09-06] - Implementação do Módulo FO-PAT-02 e Painel Executivo no `solutis-agile-frontend`
- **Descrição**: Desenvolvimento completo da interface do formulário FO-PAT-02 (Avaliação Técnica, Reaproveitamento, Descarte e Baixa Patrimonial) e do Painel Executivo de Sustentabilidade (ESG) e Eficiência Financeira no portal principal `solutis-agile-frontend`.
- **Arquivos afetados**:
  - `solutis-agile-frontend/src/types/AssetEvaluation.ts`
  - `solutis-agile-frontend/src/services/api/asset-evaluation.ts`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationList.ts`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationForm.ts`
  - `solutis-agile-frontend/src/hooks/asset-evaluation/useAssetEvaluationCalculations.test.ts`
  - `solutis-agile-frontend/src/components/asset-evaluations/executive-dashboard.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/evaluations-table.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/summary-kpi-bar.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/identification-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/technical-evaluation-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/components-matrix-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/esg-weight-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/financial-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/compliance-attachments-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/approvals-section.tsx`
  - `solutis-agile-frontend/src/components/asset-evaluations/form/evaluation-form.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/new/index.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/asset-evaluations/$id.tsx`
  - `solutis-agile-frontend/src/routes/_dashboard/dashboard/index.tsx`
  - `.spec/project-overview.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Painel Executivo ESG**: Cards agregados de KPIs e visualização em gráfico circular (RingProgress) da Taxa Média de Reaproveitamento ESG, Redução de Resíduos Eletrônicos e Balanço de Massa (kg reaproveitado, reciclado e descartado).
  - **Formulário FO-PAT-02 Modular**: Estrutura modular em 7 seções com autopreenchimento de bens cadastrados, matriz dinâmica de peças com autocompletar do catálogo compartilhado, cálculo reativo de % de reaproveitamento e economia estimada em R$, checklist de conformidade com upload de evidências e rascunho em localStorage.
  - **Aprovação e Baixa**: Modal de confirmação para aprovação formal integrada à baixa do ativo no backend.
  - **Navegação Integrada**: Adicionado link na dashboard principal sob o grupo Patrimônio e rotas dedicadas (`/_dashboard/asset-evaluations`, `new/` e `$id`).
  - **Exportação CSV e Impressão**: Suporte nativo à exportação de planilhas CSV e impressão formatada do laudo técnico.

## [2026-09-05] - Implementação Completa do Módulo FO-PAT-02 (Avaliação Técnica, Reaproveitamento e Baixa Patrimonial)
- **Descrição**: Criação do módulo `asset_evaluation` no `solutis_manager_back` para emissão do formulário FO-PAT-02, cálculos ESG de taxa de reaproveitamento e economia estimada financeira, matriz dinâmica de componentes com catálogo de autocompletar, anexos comprobatórios, Painel Executivo com KPIs consolidados, aprovação e baixa real do ativo (status `DESCARTE`), migration Alembic e suíte de testes unitários automatizados (TDD).
- **Arquivos afetados**:
  - `solutis_manager_back/src/asset_evaluation/models.py`
  - `solutis_manager_back/src/asset_evaluation/schemas.py`
  - `solutis_manager_back/src/asset_evaluation/service.py`
  - `solutis_manager_back/src/asset_evaluation/router.py`
  - `solutis_manager_back/src/asset_evaluation/__init__.py`
  - `solutis_manager_back/src/asset/models.py`
  - `solutis_manager_back/src/main.py`
  - `solutis_manager_back/alembic/versions/2026-09-05_200000_add_asset_evaluation_tables.py`
  - `solutis_manager_back/src/tests/test_asset_evaluation.py`
  - `.spec/project-overview.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Módulo `asset_evaluation`**: Submódulo com arquitetura desacoplada implementando regras de negócio do FO-PAT-02 e protocolo `FO-PAT-02-YYYYMMDD-XXXX`.
  - **Modelos e Tabelas**: Criação das tabelas `asset_technical_evaluation`, `asset_evaluation_component`, `asset_catalog_component` e `asset_evaluation_attachment` com migration Alembic (`a1e4c02f09b1`) e carga inicial de 17 componentes padrão.
  - **Painel Executivo e Cálculos**: Agregação de métricas em `/v1/asset-evaluations/metrics/` (% ESG médio, pesos reaproveitados/descartados/reciclados e economia estimada).
  - **Baixa do Ativo**: Fluxo de aprovação em `/v1/asset-evaluations/{id}/approve/` que atualiza o `AssetModel` para `active=False` e status `DESCARTE (8)`.
  - **Rotas e API Gateway**: Router registrado sob o prefixo `/v1/asset-evaluations` no `main.py`.
  - **Cobertura de Testes**: Suíte em `test_asset_evaluation.py` cobrindo geração de protocolo, cálculos ESG/financeiros, autopreenchimento de ativos, catálogo e endpoints REST.

## [2026-09-05] - Atualização de Versões dos Serviços e Preparação para Deploy Remoto
- **Descrição**: Incremento semântico das versões dos serviços que receberam alterações de código (`solutis-agile-frontend` e `solutis_manager_back`), aprimoramento da detecção de versões já incrementadas localmente no script `update_versions.py` e validação com suíte de testes.
- **Arquivos afetados**:
  - `solutis-agile-frontend/package.json`
  - `solutis_manager_back/pyproject.toml`
  - `.agents/update_versions.py`
  - `.agents/skills/deploy/scripts/remote_deploy.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Incremento de Versões**:
    - `solutis-agile-frontend`: `2.7.3` ➡️ `2.7.4`
    - `solutis_manager_back`: `1.26.3` ➡️ `1.26.4`
  - **Otimização no Versionamento**:
    - `update_versions.py` agora compara a versão dos serviços em alteração local com a do `HEAD` do git, evitando bumps redundantes quando a versão já foi atualizada.
    - `remote_deploy.py` atualizado para integrar a checagem com o comportamento local idempotente.
  - **Qualidade e Testes**:
    - Suíte de testes unitários do backend `test_document_master_permissions.py` (6 testes) e de deploy `test_remote_deploy.py` (11 testes) executados com 100% de sucesso. Formatação com `ruff` aplicada.

## [2026-09-05] - Criação da Tool e Skill de Deploy Remoto via SSH (Host Solutis)
- **Descrição**: Criação de uma tool dedicada (`remote_deploy.py`) e da skill `deploy` para executar o script `deploy.sh` remotamente no servidor `Solutis` (`172.21.3.225`) via SSH com canal PTY para comandos `sudo`, incorporando verificação prévia de versões dos serviços, protocolo estrito de sigilo de credenciais e diagnóstico orientativo de VPN.
- **Arquivos afetados**:
  - `.agents/skills/deploy/scripts/remote_deploy.py`
  - `.agents/skills/deploy/tests/test_remote_deploy.py`
  - `.agents/skills/deploy/tests/__init__.py`
  - `.agents/skills/deploy/SKILL.md`
  - `.agents/AGENTS.md`
  - `.spec/project-overview.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Tool Executável (`remote_deploy.py`)**:
    - Resolve configurações SSH a partir do arquivo `~/.ssh/config` para o alias `Solutis` (`172.21.3.225`, `pedro`, `22`).
    - **Garantia de Versões**: Analisa os serviços via `.agents/update_versions.py` e impede deploys se houver alterações de código sem incremento de versão correspondente (com opção de `--auto-bump`).
    - **Segurança de Senhas**: Consome a senha com segurança (`SOLUTIS_SSH_PASSWORD` ou prompt) e aplica filtros de mascaramento absoluto em tempo real em todas as saídas, prevenindo qualquer vazamento em logs ou mensagens de erro.
    - **Suporte a Sudo**: Inicia sessão SSH com canal PTY via `paramiko`, intercepta os prompts de sudo (`[sudo] password for...`) e transmite a senha de forma automatizada e protegida.
    - **Diagnóstico de VPN**: Trata timeouts e falhas de conexão de rede emitindo mensagem amigável e direta para que o usuário verifique se a VPN corporativa da Solutis está conectada.
  - **Skill de Agente (`deploy/SKILL.md`)**:
    - Padroniza o fluxo do agente: obriga a leitura de especificações (`spec-reader`), checagem prévia de versões, solicitação formal da senha ao usuário antes de qualquer comando remoto e atualização do histórico (`spec-updater`).
  - **Cobertura de Testes (TDD)**:
    - 11 testes unitários automatizados em `test_remote_deploy.py` validando resolução SSH, segurança de senhas, checagem de versões, envio de sudo e tratamento de erro de conexão com VPN.

## [2026-09-05] - Permissão MASTER para Alteração e Remoção de Arquivos de Comodato e Distrato (SoftDelete)
- **Descrição**: Implementação de controle estrito de permissão para que **apenas o grupo de usuários MASTER** possa alterar ou remover arquivos já enviados de comodato e distrato. O usuário MASTER pode remover o documento anterior (com SoftDelete) ou subir um novo diretamente (com modal de confirmação de substituição alertando sobre a exclusão do arquivo anterior).
- **Arquivos afetados**:
  - `solutis_manager_back/src/document/service.py`
  - `solutis_manager_back/src/document/router.py`
  - `solutis_manager_back/src/tests/test_document_master_permissions.py`
  - `solutis-agile-frontend/src/hooks/lending/useContractTab.ts`
  - `solutis-agile-frontend/src/components/lendings/tabs/contract-tab.tsx`
  - `solutis-agile-frontend/src/hooks/lending/useRevokeTab.ts`
  - `solutis-agile-frontend/src/components/lendings/tabs/revoke-tab.tsx`
  - `solutis-agile-frontend/src/components/lendings/tabs/contract-tab.master.test.tsx`
  - `solutis-agile-frontend/src/components/lendings/tabs/revoke-tab.master.test.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Backend (`solutis_manager_back`)**:
    - `upload_contract` e `upload_revoke_contract`: Validação para barrar (HTTP 403 Forbidden) usuários não pertencentes ao grupo MASTER quando já existir um documento ativo no comodato/distrato.
    - Endpoints `DELETE /documents/contracts/{lending_id}/file/` e `DELETE /documents/contracts/revoke/{lending_id}/file/`: Permite que apenas o grupo MASTER remova arquivos com SoftDelete (`deleted = True` em `DocumentModel`), desvinculando do comodato e retornando o status para pendente ("Arquivo pendente" ou "Arquivo de distrato pendente"), revertendo o status do ativo para `EM_COMODATO` no caso do distrato.
    - Testes unitários dedicados em `test_document_master_permissions.py` validando os bloqueios de usuários não-MASTER e a correta execução de substituição e exclusão pelo MASTER.
  - **Frontend (`solutis-agile-frontend`)**:
    - Verificação de perfil `isMasterUser = profile?.group?.toUpperCase() === 'MASTER'`.
    - Exibição de botão "Remover Contrato" / "Remover Distrato" com modal de confirmação do Mantine (`modals.openConfirmModal`).
    - Exibição e habilitação da seção de upload para o usuário MASTER mesmo em contratos e distratos já assinados.
    - Modal de confirmação informativa antes da substituição de arquivo existente ("Já existe um contrato/distrato assinado... Deseja substituí-lo?").
    - Testes unitários com Vitest em `contract-tab.master.test.tsx` e `revoke-tab.master.test.tsx`.

## [2026-09-05] - Adaptação da Skill `user-alert-validation` e Inclusão nas Regras do Agente
- **Descrição**: Customização da skill `user-alert-validation` para os componentes do monorepo Solutis Agile (`solutis-agile-frontend` e `solutis-flow`) e inclusão da diretriz obrigatória de segurança nas regras globais de agente (`.agents/AGENTS.md`), prevenindo a exposição de tokens JWT, credenciais externas (Clicksign, ERP TOTVS), senhas e erros brutos de backend na interface do usuário.
- **Arquivos afetados**:
  - `.agents/skills/user-alert-validation/SKILL.md`
  - `.agents/AGENTS.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Regra Obrigatória do Workspace**: Inserida a regra 5 em `.agents/AGENTS.md` tornando compulsório o cumprimento das diretrizes de `user-alert-validation` em qualquer alteração de alertas, toasts ou modais nos frontends.
  - **Contextualização para o Monorepo**: Substituição das referências a projetos legados pelos frontends ativos do ecossistema (`solutis-agile-frontend` com Mantine UI e `solutis-flow` com `useToast`).
  - **Tratamento de Erros e APIs**: Alinhamento com o utilitário `normalizeApiErrors` e boas práticas de mensagens ao usuário final para respostas dos microsserviços (`manager_back`, `flow_back`, `procurement`, `report`, `sync`).

## [2026-08-25] - Refatoração do `solutis-flow` (SOLID, React TS Vite Best Practices & Integração `solutis_flow_back`)
- **Descrição**: Refatoração arquitetural do projeto frontend `solutis-flow` aplicando os princípios SOLID da skill `react-ts-vite-best-practices` (Context Splitting, Custom Hooks, utilitário `cn`, State Colocation) e integração completa aos endpoints do microsserviço `solutis_flow_back` via API Gateway.
- **Arquivos afetados**:
  - `solutis-flow/src/utils/cn.ts`
  - `solutis-flow/src/types.ts`
  - `solutis-flow/src/services/api.ts`
  - `solutis-flow/src/hooks/useAuth.ts`
  - `solutis-flow/src/hooks/useDemands.ts`
  - `solutis-flow/src/hooks/useProjects.ts`
  - `solutis-flow/src/hooks/useDashboardMetrics.ts`
  - `solutis-flow/src/hooks/useSSE.ts`
  - `solutis-flow/src/context/FlowContext.tsx`
  - `solutis-flow/src/App.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Context Splitting**: Implementado `FlowContext` dividindo estado (`FlowStateContext`) e ações (`FlowDispatchContext`) para eliminar Prop Drilling e otimizar re-renders.
  - **Arquitetura de Custom Hooks**: Lógica de negócios centralizada nos hooks `useAuth`, `useDemands`, `useProjects`, `useDashboardMetrics` e `useSSE`.
  - **Integração Backend Completa**: `api.ts` atualizado para integrar com `/demands`, `/demands/{id}/status`, `/demands/{id}/transfer`, `/demands/{id}/feedback`, `/areas`, `/cost-centers`, `/projects`, `/dashboard/metrics` e `/events/stream` do `solutis_flow_back`.
  - **Validação Estrita de Evidência**: Trata a obrigatoriedade de descrição de evidência/anexo exigida pelo backend ao alterar o status para `CONCLUIDO`.

## [2026-08-25] - Adição de Boas Práticas do Tailwind CSS na Skill `react-ts-vite-best-practices`
- **Descrição**: Ampliação da skill `react-ts-vite-best-practices` incluindo guia de boas práticas para Tailwind CSS (utilitário `cn()`, CVA para gerenciamento de variantes, mapeamento estático no JIT, dark mode com variáveis CSS) e atualização do template de componentes.
- **Arquivos afetados**:
  - `.agents/skills/react-ts-vite-best-practices/SKILL.md`
  - `.agents/skills/react-ts-vite-best-practices/references/tailwind-best-practices.md`
  - `.agents/skills/react-ts-vite-best-practices/templates/component-solid-template.tsx`
  - `.agents/skills/react-ts-vite-best-practices/templates/utils/cn.ts`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - Adicionado guia de boas práticas em Tailwind CSS cobrindo prevenção de conflitos de especificidade, suporte a CVA e organização de estilos.

## [2026-08-25] - Criação da Skill `react-ts-vite-best-practices`
- **Descrição**: Criação de uma skill completa de desenvolvimento para aplicações ReactJS com TypeScript e Vite, focada nos princípios SOLID, otimização de Custom Hooks e Context API, State Colocation e eliminação de Prop Drilling.
- **Arquivos afetados**:
  - `.agents/skills/react-ts-vite-best-practices/SKILL.md`
  - `.agents/skills/react-ts-vite-best-practices/references/solid-in-react.md`
  - `.agents/skills/react-ts-vite-best-practices/references/state-and-context.md`
  - `.agents/skills/react-ts-vite-best-practices/references/custom-hooks-architecture.md`
  - `.agents/skills/react-ts-vite-best-practices/references/vite-performance-optimization.md`
  - `.agents/skills/react-ts-vite-best-practices/templates/component-solid-template.tsx`
  - `.agents/skills/react-ts-vite-best-practices/templates/custom-hook-template.ts`
  - `.agents/skills/react-ts-vite-best-practices/templates/context-template.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Skill de Agente**: Disponibilizado guia completo de boas práticas, padrões arquiteturais SOLID, templates reutilizáveis e referências detalhadas para acelerar e padronizar o desenvolvimento frontend React/TS no repositório.

## [2026-08-25] - Criação do Microsserviço `solutis_flow_back` (Governança Operacional, Event-Driven SSE & ACL Independente)
- **Descrição**: Criação completa do novo microsserviço backend `solutis_flow_back` (Python 3.13 + FastAPI + SQLModel + Dramatiq + SSE), com banco de dados isolado, controle de ACL local independente do `manager_back`, referências a usuários via IDs inteiros indexados, integração ao API Gateway do `solutis_manager_back` e conexões em tempo real para o frontend `solutis-flow`.
- **Arquivos afetados**:
  - `solutis_flow_back/pyproject.toml`
  - `solutis_flow_back/.pre-commit-config.yaml`
  - `solutis_flow_back/Dockerfile`
  - `solutis_flow_back/src/config.py`
  - `solutis_flow_back/src/database.py`
  - `solutis_flow_back/src/security.py`
  - `solutis_flow_back/src/models/` (`demand.py`, `area.py`, `cost_center.py`, `project.py`, `demand_observer.py`, `transfer_request.py`, `feedback.py`, `alert.py`, `sop.py`, `recurring_task.py`, `attachment.py`, `comment.py`, `acl.py`)
  - `solutis_flow_back/src/schemas/demand.py`
  - `solutis_flow_back/src/events/` (`broker.py`, `sse_manager.py`, `actors.py`)
  - `solutis_flow_back/src/worker.py`
  - `solutis_flow_back/src/api/v1/` (`demands.py`, `events.py`, `areas.py`, `projects.py`, `dashboard.py`, `acl.py`)
  - `solutis_flow_back/src/main.py`
  - `solutis_flow_back/src/tests/` (`conftest.py`, `test_demands.py`, `test_events.py`, `test_security.py`, `test_acl.py`)
  - `solutis_manager_back/src/proxy/config.py`
  - `solutis_manager_back/src/proxy/routes.py`
  - `solutis_manager_back/src/tests/test_proxy_gateway.py`
  - `docker-compose.dev.yml`
  - `solutis-flow/src/services/api.ts`
  - `solutis-flow/src/hooks/useSSE.ts`
  - `solutis-flow/src/App.tsx`
  - `.spec/project-overview.md`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Novo Microsserviço**: `solutis_flow_back` criado e estruturado com suporte a TDD.
  - **Arquitetura Baseada em Eventos**: Fila assíncrona gerenciada via Dramatiq worker com broker Redis e fallback `StubBroker` para testes.
  - **Notificações SSE**: Transmissão em tempo real via Server-Sent Events (`/api/v1/events/stream`) com filtragem de permissões por usuário.
  - **Validação Estrita de Evidências**: Bloqueio no backend que impede transição para status `CONCLUIDO` se não houver descrição de justificativa/evidência de prova (retorna HTTP 400).
  - **Gateway Roteado**: Configurado o `solutis_manager_back` como Auth Proxy Gateway para todas as rotas `/v1/flow/...`.
  - **Banco de Dados Desacoplado**: Banco isolado do `solutis_flow_back` com campos `user_id` inteiros indexados sem FKs inter-bancos.

## [2026-07-29] - Atualização do Departamento na Avaliação do Compliance | Sustentabilidade
- **Descrição**: Alteração do departamento de "Financeiro" para "Compliance e Sustentabilidade" na etapa de "Avaliação do Compliance | Sustentabilidade" do fluxo de aprovação de fornecedores, aplicando a mudança tanto para novos fluxos quanto para os já existentes.
- **Arquivos afetados**:
  - `solutis_procurement/src/supplier/fixtures/approval_steps.json`
  - `solutis_procurement/src/supplier/tests/conftest.py`
  - `solutis_procurement/src/supplier/tests/test_ninja_v1_api.py`
  - `solutis_procurement/src/supplier/migrations/0037_update_compliance_evaluation_department.py`
  - `solutis_procurement/pyproject.toml`
  - `solutis-agile-frontend/src/components/suppliers/form/approval-workflow-tab.tsx`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Fixtures e Testes**: Atualizado o departamento do passo `Avaliação do Compliance | Sustentabilidade` em `approval_steps.json` e `conftest.py` para `"Compliance e Sustentabilidade"`. Criado teste unitário dedicado em `test_ninja_v1_api.py`.
  - **Migração do Banco de Dados**: Criada migração Django `0037_update_compliance_evaluation_department.py` em `solutis_procurement` para atualizar os registros existentes de `ApprovalStep` que contêm "Compliance" no nome para o novo departamento.
  - **Exibição no Frontend**: Adicionada regra de fallback em `approval-workflow-tab.tsx` para garantir a exibição do nome `"Compliance e Sustentabilidade"` para a etapa de compliance no frontend.
  - **Versões**: `solutis_procurement` (`2.18.1` ➡️ `2.18.2`), `solutis-agile-frontend` (`2.7.2` ➡️ `2.7.3`).

## [2026-07-29] - Automação da Execução de Migrations no Deploy dos Serviços de Backend
- **Descrição**: Configuração do deploy dos serviços de backend (`solutis_manager_back` e `solutis_procurement`) para executarem automaticamente suas migrations de banco de dados (Alembic e Django Migrations) antes de iniciarem o servidor HTTP ao realizar o deploy de novas versões.
- **Arquivos afetados**:
  - `docker-compose.prod.yml`
  - `docker-compose.dev.yml`
  - `deploy.sh`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **`docker-compose.prod.yml`**: Atualizado o comando de inicialização do container `agile-back` (`solutis_manager_back`) para executar `uv run alembic upgrade head` antes de iniciar o `uvicorn`. Mantida a execução de `python manage.py migrate --noinput` para o `solutis-procurement`.
  - **`docker-compose.dev.yml`**: Atualizada a inicialização do `agile-back` em ambiente dev/local para também rodar `uv run alembic upgrade head` antes de iniciar o servidor com `--reload`.
  - **`deploy.sh`**: Incluídos logs explicativos no fluxo de deploy para sinalizar a execução de migrations do banco de dados quando novas versões dos microsserviços de backend forem implantadas.

## [2026-07-29] - Correção do Erro de Validação de Data na Criação de Colaboradores (`solutis_manager_back` & `solutis-agile-frontend`)
- **Descrição**: Solução do erro de validação `"Input should be a valid date or datetime, invalid character in year"` exibido ao submeter o formulário de cadastro/edição de colaboradores.
- **Arquivos afetados**:
  - `solutis_manager_back/src/people/schemas.py`
  - `solutis_manager_back/src/tests/test_people.py`
  - `solutis_manager_back/pyproject.toml`
  - `solutis-agile-frontend/src/hooks/employee/useEmployee.ts`
  - `solutis-agile-frontend/package.json`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Tratamento de Datas no Frontend**: Criada a função `formatDateToISO` em `useEmployee.ts` para converter de forma segura qualquer formato de data (`Date` objeto, string no padrão brasileiro `DD/MM/YYYY`, ou timestamp ISO) para o formato padrão ISO `YYYY-MM-DD` antes do envio da requisição.
  - **Parsing Flexível de Datas no Backend**: Adicionado `@field_validator` com `mode="before"` em `NewEmployeeSchema` e `UpdateEmployeeSchema` no backend para aceitar e converter strings de data no formato brasileiro `DD/MM/YYYY`, timestamps ISO (`YYYY-MM-DDTHH:MM:SS`) e strings vazias/indefinidas (`""`, `"undefined"`, `None`) antes da validação do Pydantic.
  - **Cobertura de Testes (TDD)**: Adicionado o teste `test_new_employee_schema_parses_brazilian_dates` em `test_people.py` para garantir a conversão correta de datas no formato `DD/MM/YYYY` sem lançar erro de validação.
  - **Versões**: `solutis_manager_back` (`1.26.2` ➡️ `1.26.3`), `solutis-agile-frontend` (`2.7.1` ➡️ `2.7.2`).
- **Descrição**: Resolução do erro 500 ao acessar a tela de fornecedores. Adicionadas as regras de roteamento proxy no `PROXY_ROUTES` do `solutis_manager_back` para os endpoints do microsserviço `procurement` (`/v1/suppliers-list/`, `/v1/suppliers/`, `/v1/domain/`, `/v1/approval/`, `/v1/attachments/`, `/v1/attachment-types/`, `/v1/responsibility-matrix/`, `/v1/evaluation/`).
- **Arquivos afetados**:
  - `solutis_manager_back/src/proxy/routes.py`
  - `solutis_manager_back/src/tests/test_proxy_gateway.py`
  - `solutis_manager_back/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **`solutis_manager_back`**: Bump de versão de `1.26.1` ➡️ `1.26.2`.
  - **Proxy Routing**: Corrigida a falha de correspondência em `match_route_rule` que retornava HTTP 403 (provocando o erro 500 no frontend ao renderizar o boundary da rota de fornecedores) por ausência do padrão regex para `/v1/suppliers-list/` e demais endpoints do procurement.
  - **Cobertura de Testes**: Atualizado `test_proxy_gateway.py` para validar a correspondência das novas rotas de fornecedores e domínios no gateway.
- **Descrição**: Atualização incremental das versões dos serviços modificados nos últimos commits seguindo as regras de versionamento semântico.
- **Arquivos afetados**:
  - `solutis-agile-frontend/package.json`
  - `solutis_manager_back/pyproject.toml`
  - `solutis_procurement/pyproject.toml`
  - `solutis_report/pyproject.toml`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **`solutis-agile-frontend`**: `2.7.0` ➡️ `2.7.1`
  - **`solutis_manager_back`**: `1.26.0` ➡️ `1.26.1`
  - **`solutis_procurement`**: `2.18.0` ➡️ `2.18.1`
  - **`solutis_report`**: `1.3.1` ➡️ `1.3.2`

## [2026-07-29] - Atualização do Departamento na Avaliação do Gestor (Fluxo de Aprovação de Fornecedores)
- **Descrição**: Alteração do departamento de "Administrativo" para "Gestor" na etapa de "Avaliação do Gestor" do fluxo de aprovação de fornecedores.
- **Arquivos afetados**:
  - `solutis_procurement/src/supplier/fixtures/approval_steps.json`
  - `solutis_procurement/src/supplier/tests/conftest.py`
  - `solutis_procurement/src/supplier/tests/test_ninja_v1_api.py`
  - `solutis_procurement/src/supplier/migrations/0036_update_manager_evaluation_department.py`
  - `solutis-agile-frontend/src/components/suppliers/form/approval-workflow-tab.tsx`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Fixtures e Testes**: Atualizado o departamento do passo `Avaliação do Gestor` em `approval_steps.json` e `conftest.py` para `"Gestor"`.
  - **Migração do Banco de Dados**: Criada migração Django `0036_update_manager_evaluation_department.py` em `solutis_procurement` para atualizar os registros existentes de `ApprovalStep` com nome "Avaliação do Gestor" no banco de dados.
  - **Exibição no Frontend**: Ajustada a renderização em `approval-workflow-tab.tsx` para garantir a exibição de `"Gestor"` para o passo "Avaliação do Gestor".

## [2026-07-29] - Correção TDD na Criação de Colaboradores e Tratamento de Erros da API
- **Descrição**: Solução dos problemas de criação de colaboradores no formulário (etapa de Endereço) e aprimoramento da normalização de mensagens de erro FastAPI na interface frontend via TDD.
- **Arquivos afetados**:
  - `solutis_manager_back/src/people/schemas.py`
  - `solutis_manager_back/src/tests/test_people.py`
  - `solutis_report/src/core/logging.py`
  - `solutis-agile-frontend/src/lib/api-errors.ts`
  - `solutis-agile-frontend/src/lib/api-errors.test.ts`
  - `solutis-agile-frontend/src/lib/validations/employee.ts`
  - `solutis-agile-frontend/src/hooks/employee/useEmployee.ts`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Tratamento de Endereço no Frontend**: `useEmployee.ts` agora formata o endereço de maneira nula-segura, prevenindo a injeção da palavra `"UNDEFINED"` na string do endereço caso o complemento seja omitido.
  - **Validação Zod Flexível**: `employeeAddressSchema` atualizado para aceitar `complement` (Complemento) opcional.
  - **Coerção de Strings Vazias no Backend**: Adicionados `@field_validator` em `NewEmployeeSchema` no backend para converter campos opcionais (`role`, `code`, `employer_contract_date`, `employer_end_contract_date`, `employer_number`) vindos como string vazia (`""`) em `None`, prevenindo erros de validação HTTP 422.
  - **Suporte a Erros do FastAPI (`api-errors.ts`)**: `normalizeApiErrors` atualizado para interpretar o padrão `loc` e `msg` das respostas 422 do FastAPI, exibindo a mensagem amigável no toast e apontando o erro diretamente no campo do formulário.
  - **Cobertura de Testes (TDD)**: Criados testes no backend em `test_people.py` (para validar a coerção de campos opcionais com string vazia e montagem de endereço limpo) e no frontend em `api-errors.test.ts` (para validar normalização de erros FastAPI e respostas customizadas).

## [2026-07-29] - Otimização dos Testes do Backend e Correção da Criação de Colaboradores
- **Descrição**: Otimização do tempo de execução da suíte de testes unitários do `solutis_manager_back` (fast-path com SQLite em memória e cache de verificação MySQL) e correção dos erros na criação de colaboradores.
- **Arquivos afetados**:
  - `solutis_manager_back/src/config.py`
  - `solutis_manager_back/conftest.py`
  - `solutis_manager_back/src/tests/base.py`
  - `solutis_manager_back/src/people/schemas.py`
  - `solutis_manager_back/src/people/service.py`
  - `solutis_manager_back/src/tests/test_people.py`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - **Performance de Testes**: A suíte de testes unitários agora roda por padrão com SQLite em memória (`TEST_DATABASE_URL="sqlite:///:memory:"` e `USE_SQLITE_TEST="true"` em `conftest.py`), eliminando o timeout de conexão de 5s por teste quando o MySQL não está rodando localmente.
  - **Correção da Criação de Colaborador**:
    - Truncamento seguro e suporte a RG (`nationalIdentification`) opcional no schema e serviço para evitar erros de validação HTTP 422.
    - `__generate_code` atualizado para tratar banco sem colaboradores anteriores (`last_employee is None`) e nomes vazios sem lançar `AttributeError` ou `IndexError`.
    - Verificação de CPF duplicado (`taxpayer_identification`) agora valida todos os registros da tabela `employees` (independentemente de `legal_person`), retornando HTTP 400 amigável em vez de `IntegrityError` (500).
    - Tolerância a valores nulos em relacionamentos opcionais na serialização de colaboradores.

## [2026-07-29] - Atualização do Detalhamento dos Componentes em Project Overview
- **Descrição**: Atualização detalhada das responsabilidades de cada serviço (`solutis_manager_backend`, `solutis_procurement`, `solutis_report`, `solutis-agile-front`, `solutis-flow` e `solutis-sync`) em `.spec/project-overview.md`.
- **Arquivos afetados**:
  - `.spec/project-overview.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - Visão geral enriquecida com a discriminação completa dos módulos de cada serviço (como Auth/Authz, Comodato, Ativos, Clicksign e Auth Proxy no Backend Manager, Flow para gestão de atividades e Report v2).

## [2026-07-29] - Criação do Framework de Especificação (.spec) e Skills do Agente
- **Descrição**: Criação das skills `spec-updater` e `spec-reader`, configuração de regras em `.agents/AGENTS.md` e inicialização da estrutura da pasta `.spec/` para documentação viva do projeto.
- **Arquivos afetados**:
  - `.agents/skills/spec-updater/SKILL.md`
  - `.agents/skills/spec-reader/SKILL.md`
  - `.agents/AGENTS.md`
  - `.spec/project-overview.md`
  - `.spec/architecture.md`
  - `.spec/changes-log.md`
- **Impacto / Mudanças principais**:
  - O agente agora lê a pasta `.spec/` no início de cada ação (`spec-reader`) e atualiza o histórico e entendimento do projeto a cada alteração feita no código (`spec-updater`).
