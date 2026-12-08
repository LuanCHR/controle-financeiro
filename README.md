<div align="center">

# Controle Financeiro

**Aplicação web de finanças pessoais com CRUD completo, banco SQL, análise de dados com pandas e dashboard interativo.**

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-1.50%2B-FF4B4B?logo=streamlit&logoColor=white)
![pandas](https://img.shields.io/badge/pandas-2.2%2B-150458?logo=pandas&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-6.0%2B-3F4F75?logo=plotly&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-3-003B57?logo=sqlite&logoColor=white)
![pytest](https://img.shields.io/badge/testes-88%20passando-0A9EDC?logo=pytest&logoColor=white)
[![CI](https://github.com/SEU-USUARIO/controle-financeiro/actions/workflows/tests.yml/badge.svg)](https://github.com/SEU-USUARIO/controle-financeiro/actions)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT-green)

<!-- Depois de publicar no Streamlit Cloud, descomente a linha abaixo e troque SEU-APP: -->
<!-- **[Ver demo online](https://SEU-APP.streamlit.app)** -->

![Dashboard, visão geral](docs/screenshots/dashboard-visao-geral.png)

</div>

## Sumário

- [Sobre o projeto](#sobre-o-projeto)
- [Funcionalidades](#funcionalidades)
- [Telas](#telas)
- [Tecnologias](#tecnologias)
- [Arquitetura](#arquitetura)
- [Modelo de dados](#modelo-de-dados)
- [Decisões técnicas](#decisões-técnicas)
- [Como executar](#como-executar)
- [Testes e qualidade](#testes-e-qualidade)
- [Deploy](#deploy)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Próximos passos](#próximos-passos)
- [Autor](#autor)
- [Licença](#licença)

## Sobre o projeto

Planilhas de gastos costumam virar uma bagunça: valores digitados errado, categorias duplicadas e nenhuma visão clara de para onde o dinheiro vai. O **Controle Financeiro** resolve isso com um app que valida os dados na entrada, guarda tudo em um banco SQL e transforma os lançamentos em indicadores e gráficos.

O projeto foi construído para demonstrar, em um só lugar, as etapas de um fluxo de dados de ponta a ponta:

| Competência | Onde aparece |
|---|---|
| Modelagem e SQL | Esquema relacional com chaves estrangeiras, restrições e índices (`finance/db.py`) |
| CRUD completo | Transações, categorias e orçamentos: criar, listar, editar, excluir |
| Cálculos e análise de dados | Saldo, taxa de poupança, médias, variação mensal, projeção de gastos (`finance/analytics.py`) |
| Visualização de dados | Cinco gráficos Plotly com identidade visual própria (`finance/charts.py`) |
| Interface web | Aplicação multipágina em Streamlit com tema e CSS próprios |
| Qualidade de software | 88 testes automatizados e integração contínua no GitHub Actions |

## Funcionalidades

**Transações**
- Cadastro de receitas e despesas com data, descrição, categoria e valor
- Filtros por período, categoria, tipo e busca por texto
- Edição e exclusão ao clicar em uma linha da tabela
- Exportação do resultado filtrado em CSV, pronto para abrir no Excel brasileiro (`;` e vírgula decimal)

**Categorias e orçamentos**
- Categorias de receita e de despesa com proteção contra duplicidade e contra exclusão de categoria em uso
- Limite mensal por categoria de despesa, com acompanhamento do consumo

**Dashboard**
- *Visão geral:* receitas, despesas, saldo e taxa de poupança do período; evolução mensal; despesas por categoria; saldo acumulado; maiores despesas
- *Mês em foco:* comparação com o mês anterior, consumo do orçamento por categoria com status (dentro do limite, atenção, estourado), gasto acumulado dia a dia e projeção de fechamento do mês

**Dados de exemplo**
- Um clique carrega 12 meses de movimentações geradas de forma determinística, para conhecer o app sem digitar nada

## Telas

### Dashboard: visão geral
![Visão geral](docs/screenshots/dashboard-visao-geral.png)

### Dashboard: mês em foco
Comparação com o mês anterior, orçamento por categoria e projeção de fechamento.

![Mês em foco](docs/screenshots/dashboard-mes-em-foco.png)

### Transações
Filtros, resumo do período, exportação em CSV e edição direto pela tabela.

![Transações](docs/screenshots/transacoes.png)

### Categorias e orçamentos
![Categorias e orçamentos](docs/screenshots/categorias-orcamentos.png)

## Tecnologias

| Tecnologia | Uso no projeto | Por que foi escolhida |
|---|---|---|
| **Python 3.11+** | Linguagem do projeto inteiro | Ecossistema de dados maduro e tipagem moderna |
| **SQLite** (`sqlite3`) | Persistência dos dados | Banco SQL real, sem servidor, que acompanha o projeto em um único arquivo |
| **pandas** | Agregações, séries mensais, médias e projeções | Padrão para análise de dados tabulares |
| **Plotly** | Gráficos interativos com dica de valores | Interatividade pronta e controle total do visual |
| **Streamlit** | Interface web e navegação entre páginas | Permite focar na lógica e publicar com facilidade |
| **pytest** | Testes unitários e de interface (`AppTest`) | Testes curtos e legíveis, com fixtures reutilizáveis |
| **GitHub Actions** | Execução dos testes a cada push | Garante que o código publicado sempre passa nos testes |
| **HTML + CSS** | Identidade visual (fontes Bitter e DM Sans, painéis, faixa de totais) | Acabamento além do tema padrão do Streamlit |

## Arquitetura

As camadas são separadas para que a lógica de negócio possa ser testada sem abrir o Streamlit.

```mermaid
flowchart LR
    subgraph UI["Interface (Streamlit)"]
        APP["app.py<br/>navegação"]
        V1["views/dashboard.py"]
        V2["views/transactions.py"]
        V3["views/categories.py"]
    end
    subgraph CORE["Núcleo (sem Streamlit)"]
        AN["analytics.py<br/>pandas"]
        CH["charts.py<br/>Plotly"]
        FM["formatting.py<br/>R$ e datas"]
        DB["db.py<br/>CRUD e validação"]
    end
    SQL[("SQLite<br/>financas.db")]

    APP --> V1 & V2 & V3
    V1 --> AN --> DB
    V1 --> CH
    V2 --> DB
    V3 --> DB
    DB --> SQL
    AN --> FM
    CH --> FM
```

Fluxo de uma tela do dashboard: a *view* pede os lançamentos ao `db.py`, entrega o resultado ao `analytics.py` (funções puras que devolvem DataFrames), passa esses DataFrames ao `charts.py` e renderiza as figuras.

## Modelo de dados

```mermaid
erDiagram
    categories ||--o{ transactions : classifica
    categories ||--o| budgets : limita

    categories {
        int id PK
        text name "UNIQUE, sem diferenciar maiúsculas"
        text kind "receita ou despesa"
    }
    transactions {
        int id PK
        text date
        text description
        int amount_cents "CHECK maior que zero"
        int category_id FK "ON DELETE RESTRICT"
    }
    budgets {
        int id PK
        int category_id FK "ON DELETE CASCADE"
        int monthly_limit_cents
    }
```

## Decisões técnicas

- **Dinheiro em centavos inteiros.** Valores são guardados como `INTEGER` e convertidos só na exibição, evitando erros de arredondamento de `float` (`0.1 + 0.2`).
- **O tipo (receita ou despesa) pertence à categoria.** Assim uma transação nunca fica inconsistente com sua categoria, e relatórios não dependem de um campo repetido.
- **Integridade no banco, não só na tela.** Chave estrangeira com `RESTRICT`, `CHECK (amount > 0)` e nomes únicos sem diferenciar maiúsculas. Mesmo que a interface mude, os dados continuam consistentes.
- **Análise em funções puras.** `analytics.py` recebe e devolve DataFrames, sem estado e sem Streamlit, o que torna cada cálculo testável isoladamente.
- **Meses sem movimento aparecem com zero.** A série mensal é completada, então gráficos e médias não "pulam" meses.
- **Projeção baseada no histórico.** O fechamento do mês estimado é o gasto até hoje somado à média dos últimos 3 meses proporcional aos dias restantes. Sem histórico, usa projeção linear.
- **`None` em vez de infinito.** Variação sobre um mês zerado e taxa de poupança sem receita retornam `None`, e a interface mostra um traço em vez de um número sem sentido.
- **Uma conexão por execução.** Cada rerun do Streamlit abre e fecha a própria conexão com um gerenciador de contexto, sem compartilhar estado entre sessões.
- **Sistema visual enxuto.** Painéis planos, faixa única de totais, azul para receitas e laranja para despesas em todo o app. O par de cores foi validado para daltonismo, e as cores de status (azul, âmbar, vermelho) ficam reservadas ao orçamento.

## Como executar

Requer **Python 3.11 ou superior**.

**1. Clone e entre na pasta**

```bash
git clone https://github.com/SEU-USUARIO/controle-financeiro.git
cd controle-financeiro
```

**2. Crie o ambiente virtual e instale as dependências**

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

> Se o PowerShell bloquear a ativação, rode `Set-ExecutionPolicy -Scope Process Bypass` e tente de novo.

macOS e Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**3. (Opcional) Carregue dados de exemplo**

```bash
python -m finance.seed --reset
```

Também é possível fazer isso pelo app, em *Categorias e orçamentos*, na seção "Dados de exemplo".

**4. Inicie o app**

```bash
streamlit run app.py
```

O app abre em `http://localhost:8501`. O banco é criado em `data/financas.db`; para usar outro caminho, defina a variável de ambiente `FINANCE_DB`.

## Testes e qualidade

```bash
pip install -r requirements-dev.txt
pytest
```

| Arquivo | Testes | O que cobre |
|---|---:|---|
| `test_db.py` | 39 | CRUD, validações, restrições de integridade, filtros |
| `test_analytics.py` | 20 | Totais, médias, variação, orçamento, projeção, casos limite |
| `test_app.py` | 11 | Navegação e fluxos da interface com `AppTest` |
| `test_formatting.py` | 8 | Moeda, porcentagem e rótulos de mês |
| `test_seed.py` | 7 | Dados de exemplo determinísticos |
| `test_charts.py` | 3 | Geração das figuras |
| **Total** | **88** | |

A cada push e pull request, o GitHub Actions executa a suíte em Python 3.11, 3.12 e 3.13.

## Deploy

O app pode ser publicado gratuitamente no **Streamlit Community Cloud**:

1. Suba o projeto para um repositório público no GitHub.
2. Acesse [share.streamlit.io](https://share.streamlit.io) e entre com sua conta do GitHub.
3. Clique em *Create app*, escolha o repositório e defina `app.py` como arquivo principal.
4. Publique e copie o link para o topo deste README.

> No Streamlit Cloud o banco SQLite é recriado quando o app reinicia. Use o botão de dados de exemplo para popular a demonstração.

## Estrutura do projeto

```
controle-financeiro/
├── app.py                  # Ponto de entrada e navegação
├── views/
│   ├── dashboard.py        # Visão geral e mês em foco
│   ├── transactions.py     # Listagem, filtros, edição e exportação
│   └── categories.py       # Categorias e orçamentos
├── finance/
│   ├── db.py               # Esquema SQLite, CRUD e validações
│   ├── analytics.py        # Cálculos e análises com pandas
│   ├── charts.py           # Gráficos Plotly
│   ├── formatting.py       # Formatação em padrão brasileiro
│   ├── seed.py             # Gerador de dados de exemplo
│   └── ui.py               # Componentes de interface reutilizáveis
├── assets/style.css        # Identidade visual
├── .streamlit/config.toml  # Tema do Streamlit
├── tests/                  # Suíte pytest (88 testes)
├── docs/screenshots/       # Imagens deste README
└── .github/workflows/      # Integração contínua
```

## Próximos passos

- [ ] Importação de extratos bancários em CSV
- [ ] Lançamentos recorrentes (aluguel, assinaturas)
- [ ] Metas de poupança com acompanhamento
- [ ] Autenticação e múltiplos usuários
- [ ] Troca do SQLite por PostgreSQL para uso em produção

## Autor

**Luan**, estudante de tecnologia da informação.

- LinkedIn: [SEU-LINKEDIN](https://www.linkedin.com/in/SEU-LINKEDIN)
- GitHub: [SEU-USUARIO](https://github.com/SEU-USUARIO)

## Licença

Distribuído sob a licença MIT. Veja o arquivo [LICENSE](LICENSE).
