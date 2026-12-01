---
name: budget-estimator
description: Elabora, calcula e gera orçamentos técnicos de software e PDFs executivos padronizados no ecossistema Solutis Agile com base em horas de desenvolvimento, dias úteis (4h/dia, 24h semanais), valor de Hora Pessoa (HP) parametrizável e template HTML/CSS via WeasyPrint.
---

# Budget Estimator - Orçamentos Técnicos e Geração de PDFs Executivos

Esta skill padroniza o cálculo, a estimativa de esforço e a geração de propostas de orçamento técnico de desenvolvimento de software para o ecossistema **Solutis Agile**.

---

## 📐 Parâmetros e Fórmulas de Cálculo

A estrutura de orçamento baseia-se no modelo de horas técnicas e disponibilidade semanal estabelecido para o projeto:

| Parâmetro | Padrão | Descrição |
| :--- | :---: | :--- |
| **Hora Pessoa (HP)** | **R$ 15,50** | Valor/hora cobrado pelo desenvolvimento técnico. Parametrizável por demanda. |
| **Carga Horária Semanal** | **24 horas** | Disponibilidade total de dedicação técnica por semana. |
| **Média Diária de Horas** | **4.00 h/dia** | Média de esforço por dia útil (24h ÷ 6 dias úteis ou escala equivalente). |

### Fórmulas Matemáticas
- **Cálculo de Dias Úteis:**  
  $$\text{Dias} = \frac{\text{Horas}}{4.00}$$
- **Cálculo de Horas:**  
  $$\text{Horas} = \text{Dias} \times 4.00$$
- **Valor Monetário da Atividade (R$):**  
  $$\text{Valor (R\$)} = \text{Horas} \times \text{HP}$$
- **Prazo Estimado em Semanas:**  
  $$\text{Semanas} = \frac{\text{Horas}}{24.00}$$

---

## 🗂️ Categorias Padronizadas de Atividades

Todo orçamento deve organizar as atividades nas 4 macroetapas estruturais do ecossistema:

1. **Banco de Dados (Modelagem Relacional & Migrations):**
   - Criação/alteração de entidades SQLAlchemy (`solutis_manager_back`) e Django Models (`solutis_procurement`).
   - Migrations Alembic e Django Migrations.
   - Campos estruturais, índices e campos JSON para conformidade.

2. **Backend (FastAPI, Django Ninja & Uvicorn):**
   - Endpoints REST, schemas de entrada/saída (Pydantic / Ninja Schema).
   - Lógicas de negócio complexas (ex: cálculo VCL IN RFB 1.700/2017, busca estrita por tombo/série em 3 níveis, filtros de período).
   - Serviços de sincronização assíncrona e rotinas de importação (CSV / TOTVS).
   - Gestão segura de uploads e persistência de anexos.

3. **Frontend (React 19 / Mantine UI & Vite):**
   - Formulários modulares em abas ou seções orientadas a etapas.
   - Máscaras monetárias (`parseCurrencyOrNull`), normalização de fuso horário em datas locais (`formatDateToLocalYMD`).
   - Componentes reativos (matriz de peças com `useFieldArray`, cálculo de CTA em tempo real, badges dinâmicos).
   - Visões formatadas para impressão PDF e atributos de acessibilidade/bloqueio de tradução (`notranslate`).

4. **Correções, Homologação e Testes Automatizados (TDD):**
   - Testes unitários e de integração no backend (`pytest`).
   - Testes de hooks e componentes no frontend (`vitest`).
   - Homologação de apontamentos de testes e ajustes finos.

---

## 🛠️ Ferramentas da Skill

A skill dispõe de um template executivo e de um utilitário CLI automatizado:

1. **Template HTML/CSS Paged Media:**  
   [budget_template.html](./templates/budget_template.html)  
   Formatado com CSS Paged Media (`@page`), tipografia limpa, paleta corporativa neutra e otimizado para gerar um **One-Pager Executivo (1 página A4)** sem quebra de página indesejada.

2. **Script Gerador de PDF:**  
   [generate_budget_pdf.py](./scripts/generate_budget_pdf.py)  
   Script Python que renderiza o template com Jinja2 e compila em PDF com WeasyPrint (localizado no `.venv` do projeto).

---

## 💻 Guia de Uso Rápido (Comandos CLI)

O script deve ser executado com o Python do ambiente virtual `.venv` que possui o `weasyprint` e `jinja2`:

### 1. Gerar PDF com os dados padrão do projeto
Gera o orçamento completo dos formulários de Ativos e Fornecedores:
```bash
/home/pedroglsa/projects/solutis-agile/.venv/bin/python3 \
  .agents/skills/budget-estimator/scripts/generate_budget_pdf.py \
  --output Orcamento_Solutis_Agile.pdf
```

### 2. Alterar o valor da Hora Pessoa (HP) dinamicamente
```bash
/home/pedroglsa/projects/solutis-agile/.venv/bin/python3 \
  .agents/skills/budget-estimator/scripts/generate_budget_pdf.py \
  --hp 20.00 \
  --output Orcamento_HP20.pdf
```

### 3. Gerar orçamento customizado a partir de um arquivo JSON
```bash
/home/pedroglsa/projects/solutis-agile/.venv/bin/python3 \
  .agents/skills/budget-estimator/scripts/generate_budget_pdf.py \
  --input-json /caminho/para/dados_orcamento.json \
  --output Orcamento_Customizado.pdf
```

---

## 📝 Formato do Arquivo JSON de Entrada

Para orçamentos customizados, crie um arquivo JSON com a seguinte estrutura:

```json
{
  "document_title": "Orçamento Técnico - Novo Módulo",
  "badge_title": "Proposta de Orçamento Técnico",
  "title": "Orçamento de Implementação de Software",
  "subtitle": "Implementação do Módulo X",
  "project_name": "Solutis Agile",
  "issue_date": "21/10/2026",
  "hp_rate": 15.50,
  "weekly_hours": 24,
  "daily_hours": 4.00,
  "footer_left": "Solutis Agile • Orçamento Técnico",
  "activity_groups": [
    {
      "name": "Banco de Dados (Modelagem & Migrations)",
      "hours": 16,
      "sub_items": [
        {"name": "Criação de entidades e relacionamentos", "days": 2.0},
        {"name": "Migrations de dados e constraints", "days": 2.0}
      ]
    },
    {
      "name": "Backend (FastAPI / NinjaAPI)",
      "hours": 48,
      "sub_items": [
        {"name": "Endpoints REST e regras de negócio", "days": 8.0},
        {"name": "Integração de serviços e uploads", "days": 4.0}
      ]
    },
    {
      "name": "Frontend (React 19 / Mantine UI)",
      "hours": 40,
      "sub_items": [
        {"name": "Interface de usuário e formulários", "days": 6.0},
        {"name": "Validações e integração com API", "days": 4.0}
      ]
    },
    {
      "name": "Correções e Testes Automatizados (TDD)",
      "hours": 16,
      "sub_items": [
        {"name": "Suíte de testes pytest e vitest", "days": 4.0}
      ]
    }
  ],
  "module_distribution": [
    {"name": "Módulo Principal X", "hours": 80},
    {"name": "Módulo Secundário Y", "hours": 40}
  ],
  "scope_boxes": [
    {
      "title": "Entregáveis do Módulo Principal",
      "items": [
        {"title": "Funcionalidade A", "description": "Descrição detalhada do entregável A."},
        {"title": "Funcionalidade B", "description": "Descrição detalhada do entregável B."}
      ]
    }
  ]
}
```
