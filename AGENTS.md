# LI4DER — instruções para o Codex

## Antes de trabalhar

- No primeiro trabalho, consulte [CONTEXT.md](CONTEXT.md) e [ROADMAP.md](ROADMAP.md). Nas tarefas seguintes, leia apenas as seções pertinentes; não recarregue documentos completos sem necessidade. Pesquisa: *Designing Locational Incentives for DERs*, Université Laval.
- O arquivo principal permanente é `code/LI4DER.py`. A revisão corrente é a do Git/working tree, não a que tem o maior número no nome. Se o arquivo ainda tiver um nome legado, faça a migração única descrita no CONTEXT.md, sem sobrescrever outro arquivo. Inspecione `git status --short`, `git diff` e `git rev-parse HEAD` antes de editar. Os hashes históricos são referências de reprodução, não requisitos que impeçam revisões posteriores.
- Trabalhe no projeto local Windows com Python **3.10** e o **CPLEX acadêmico/licenciado já instalado**. Não reinstale CPLEX do PyPI nem substitua a licença. Não execute milhares de casos sem o usuário autorizar.
- Consulte o estado atual e as pendências no ROADMAP.md. Não interprete propostas como implementadas ou aprovadas.

## Princípios científicos

1. Faça apenas alterações relacionadas às revisões ou às decisões explicitamente aprovadas. Preserve a metodologia e os resultados de referência quando não houver motivo para alterá-los.
2. Nunca reduza artificialmente CAPEX, O&M ou WACC, aumente preços ou force capacidade mínima para obter investimento em Wind/BESS. Não confunda hipótese econômica com erro de programação. Investimento nulo pode ser ótimo.
3. Dimensione PV, Wind, BESS kW e BESS kWh independentemente. Preserve o planejamento anual de dois estágios e NPV de 25 anos, a menos que uma mudança metodológica seja aprovada.
4. Preserve remuneração de mercado integral (preço assinado sobre energia líquida) mais bônus LI4DER público hipotético. Não conte duas vezes a energia ou o benefício. Não chame tarifa sintética de LMP observado ou equidade elétrica de equidade socioeconômica.
5. Use fontes primárias rastreáveis, coerentes com escala, região, ano monetário e unidade. Diferencie dados observados, proxies, hipóteses do usuário e resultados de simulação. Não invente referências, regras de mercado ou respostas dos revisores.
6. Conserve as restrições físicas, validação OpenDSS e reconciliação de NPV. Não transforme infeasibilidade em sucesso usando slack de corte de carga ou sobrecarga sem autorização explícita.
7. Os pesos Grid, Capacity, Spatial, Environmental variam independentemente em [0,1]. Não normalize sua soma para 1. Não chame diferenças finitas de shadow prices.

## Organização e estilo

- Um único script Python executável offline, sem plataforma web. Preserve CLI, estrutura de resultados, checkpoints e aliases de imagens/tabelas usados no artigo. Mudanças internas devem preferir funções modulares no mesmo arquivo.
- Código, comentários, nomes de variáveis e rótulos das saídas em inglês; relatórios de revisão e comunicação com o usuário em português, claros e diretos.
- Para cada revisão aprovada, edite diretamente `code/LI4DER.py`. Nunca crie cópias numeradas do script, dos documentos de contexto ou dos relatórios. O Git/GitHub mantém o histórico: conserve alterações locais, revise o diff e registre o commit de referência. Não faça commit, push, reset ou checkout destrutivo sem autorização aplicável.
- Diretório permanente de resultados: `code/results/`. Separe experimentos por finalidade e identificador de execução (data/hora, hash ou assinatura), não por versão manual do script. Mantenha os nomes internos das figuras/CSVs; não sobrescreva resultados incompatíveis. Registre commit, estado dirty, hash do código, inputs e configuração. O arquivo de relatório corrente é `reports/Relatorio_LI4DER.pdf`; preserve relatórios históricos já existentes. Não apague arquivos locais sem solicitação específica.
- Inclua relatório PDF em português com alterações, equações essenciais, fontes/links, hipóteses, resultados dos testes, limitações e divergências da versão anterior.
- Se houver alterações nos perfis, preserve a origem, série anterior e metadados (fuso, ano, unidade, transformação, SHA-256). Não modifique silenciosamente inputs usados para comparações.
- Não execute scripts de instalação desconhecidos da pasta de licença. Não inclua licença, tokens, caminhos assinados ou credenciais no Git ou em arquivos de diagnóstico.

## Acesso aos arquivos e economia de contexto

Leia por padrão somente:
- `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md` (seções necessárias);
- `code/LI4DER.py`;
- arquivos específicos do experimento escolhido em `code/results/`;
- arquivos necessários em `Iowa_Distribution_Test_Systems/OpenDSS Model/OpenDSS Model/`, apenas para executar ou auditar a simulação;
- `reports/Relatorio_LI4DER.pdf` quando relevante.

Não faça varredura recursiva geral do repositório. Não leia `venv310/`, `cplex_lib/`, `.git/`, `__pycache__/`, arquivos temporários, scripts antigos, resultados históricos ou relatórios antigos sem necessidade e autorização. A execução do Python/CPLEX e os comandos Git não exigem carregar o conteúdo dessas pastas no contexto. Se precisar de um arquivo fora do escopo, explique o motivo e pergunte antes.

Use buscas por função/símbolo, leia trechos específicos e analise CSV/NPZ/ZIP grandes programaticamente, retornando somente estatísticas e amostras relevantes. Não cole perfis anuais nem milhares de estados AC no contexto. Atualize CONTEXT.md e ROADMAP.md ao concluir revisões relevantes: estado corrente, commit, fatos verificados, decisões e pendências. Preserve histórico científico conciso; não replique conteúdo entre arquivos.

## Verificação a cada revisão

1. Inspecione código e dados de referência; formule o diagnóstico e recomende a menor correção necessária.
2. Teste sintaxe Python 3.10, imports, unidades, balanços, sinais e função objetivo. Teste casos pequenos (incluindo BESS com compra/venda e Wind em plano fixo).
3. Execute baseline anual com CPLEX, Pmax 25%, cinco dias por estação e quatro pesos 0,25; compare com referência antes de expandir.
4. Verifique probabilidades anuais, NPV, reconciliação dos fluxos, limites físicos, SOC/eficiência, AC cenário a cenário e dados exportados. Distinga teste fixo de decisão ótima.
5. Teste pesos zero e máximos, Pmax 50%/unlimited e sensibilidade reduzida apenas depois de validar o baseline; use pastas separadas para configurações incompatíveis.
6. Reporte os testes efetivamente executados, solver, versões, tempos, status e limitações. Não apresente resultado simulado como medição real.
7. Só depois da aprovação dos testes inicie a grade final. Benders somente se houver gargalo computacional comprovado; mestre de capacidades e subproblemas de despacho, com tratamento adequado para recourse discreto.

## Revisores

Identifique pedidos no formato `Revisor 3, item 4`, por exemplo. O relatório V2 permite reconstruir o resumo R3.1–R3.9; não substitui a carta original. Solicite os comentários originais dos Revisores 1, 2 e 3 quando for necessário conferir a correspondência exata ou escrever a resposta formal. Não invente itens ausentes.
