# Importação de lojas — planilha corporativa de filiais

Comando: `python manage.py import_lojas <arquivo> [--sheet ABA] [--dry-run] [--relatorio avisos.csv]`

Formatos: `.xls` (exportação corporativa "dtConsultaFilial"), `.xlsx` ou `.csv` com `;`.

> A planilha tem dados reais (IP Banco 12 de cada loja). Não a coloque no repositório:
> `.xls`, `.xlsx`, `.xlsm` e `.csv` são ignorados pelo Git, exceto as planilhas fictícias dos testes.

## Passo a passo

1. Confira que `REDES_REGRAS_ARQUIVO` aponta para o arquivo real de regras (`.env`).
   Sem ele, a importação funciona, mas a conferência de rede é pulada (o comando avisa).
2. Simule e gere o relatório:
   `python manage.py import_lojas lista_filiais.xls --dry-run --relatorio avisos.csv`
3. Revise `avisos.csv` (abre no Excel).
4. Importe de verdade: `python manage.py import_lojas lista_filiais.xls`

Pode ser repetido quando a planilha corporativa mudar: só o que mudou é atualizado.

## Colunas

| Planilha | Cadastro | Observação |
|---|---|---|
| Filial | `codigo` (Java) | Obrigatória; chave da importação |
| Hist. | `hist` | Cód. Histórico — entra no cálculo da rede da loja |
| Nome Filial | `nome` | Obrigatória |
| Endereço, Bairro, Cidade, UF | idem | UF em maiúsculas |
| Logomarca | `logomarca` | Bandeira (RAIA / DROGASIL) — entra no cálculo da rede |
| Telefone | `telefone` | Espaços colapsados; marcador sem número real (`00000000`, `(11) `) vira vazio |
| IP Banco 12 | `ip_banco_12` | `0.0.0.0` ou IP inválido vira vazio, com aviso |
| Dt. Inauguração, Insc. Estadual, CNPJ, Região | — | Ignoradas (não fazem parte do cadastro) |

A **segmentação** da loja (ADR-074) não vem da planilha e nunca é alterada pela importação.

## Avisos do relatório

| Tipo | Significado | O que fazer |
|---|---|---|
| `IP_BANCO_INVALIDO` | IP Banco 12 `0.0.0.0` ou inválido; campo ficou vazio | Corrigir na origem, se a loja estiver ativa |
| `REDE_BASE_NAO_DEFINIDA` | Rede da loja não calculável: bandeira sem regra ou Cód. Histórico inválido/fora do limite | Conferir bandeira/Hist. ou a regra de rede base |
| `IP_BANCO_FORA_DA_REDE` | IP Banco 12 não é o `.12` da rede calculada | Conferir Hist./bandeira da loja ou o IP |
| `REDE_COMPARTILHADA` | Duas filiais da mesma bandeira com o mesmo Cód. Histórico (mesma rede) | Conferir qual está certa |
| `FILIAL_REPETIDA` | Mesma Filial em duas linhas; vale a última | Remover a duplicada |
| `SEM_CODIGO` | Linha sem Filial; ignorada | — |

Nenhum aviso bloqueia a importação: o cadastro reflete a planilha corporativa, e o relatório
mostra o que precisa de atenção antes de abrir chamados para essas lojas (o gate de abertura,
ADR-071, valida a rede de cada chamado).

## Primeira simulação com a planilha real (2026-12-06, sem arquivo de regras)

3.849 filiais lidas; 3.849 entrariam; 13 com IP Banco 12 `0.0.0.0`.
Nenhuma Filial repetida; nenhum par bandeira + Cód. Histórico repetido; todo Hist. numérico.
