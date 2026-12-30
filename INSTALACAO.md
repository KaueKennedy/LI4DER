# LI4DER — Skills especializadas para o Codex

## 1. Objetivo

Cinco Skills específicas para a pesquisa *Designing Locational Incentives for DERs* (Université Laval). São instruções técnicas reutilizáveis pelo Codex, elaboradas para este projeto, não agentes externos baixados ou modelos treinados separadamente. Cada Skill contém um fluxo de diagnóstico, limites metodológicos, critérios de verificação e referências técnicas. O código e os resultados correntes são a fonte de evidência: um resultado histórico não autoriza alterações nos parâmetros.

A estrutura segue a documentação oficial do [Codex — Agent Skills](https://developers.openai.com/codex/skills/). Os conteúdos técnicos das Skills estão em inglês; estas instruções e as respostas solicitadas ao Codex estão em português.

## 2. Instalação no VS Code (Windows)

Abra no VS Code a raiz do repositório LI4DER, ou seja, a pasta `codes` que contém `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md` e a subpasta `code`. Extraia o ZIP nessa raiz, preservando a pasta oculta `.agents`. Não extraia dentro de `code/` ou `venv310/`.

No terminal PowerShell, estando na raiz do repositório:

```powershell
Get-Location
Get-Item AGENTS.md, CONTEXT.md, ROADMAP.md, code\LI4DER.py

$zip = Join-Path $HOME 'Downloads\LI4DER_Skills.zip'
Expand-Archive -LiteralPath $zip -DestinationPath (Get-Location).Path

Get-ChildItem -Force .agents\skills -Directory
Get-ChildItem .agents\skills -Recurse -Filter SKILL.md | Select-Object FullName
```

Ajuste o caminho do ZIP se o guardou em outra pasta. Se já existir algum dos cinco arquivos ou o arquivo `INSTALACAO.md`, compare antes de substituir; não use `-Force` indiscriminadamente. Se a estrutura já estiver presente, não é necessário extrair outra vez.

Estrutura esperada (arquivos existentes permanecem intactos):

```text
codes/
├── AGENTS.md
├── CONTEXT.md
├── ROADMAP.md
├── code/
│   ├── LI4DER.py
│   └── results/                 # dados locais, não incluídos neste ZIP
├── .agents/
│   └── skills/
│       ├── mathematical-optimization/SKILL.md
│       ├── power-systems-engineering/SKILL.md
│       ├── energy-economics/SKILL.md
│       ├── stochastic-modeling/SKILL.md
│       └── scientific-reviewer/SKILL.md
└── INSTALACAO.md
```

Não é necessário instalar pacotes Python, alterar o venv310, substituir CPLEX, instalar servidores MCP ou copiar a rede OpenDSS. As Skills são locais a este repositório. Não alteram o código principal nem executam simulações ao serem extraídas.

## 3. Utilização

Na extensão Codex, abra uma conversa no contexto da raiz do repositório. Use `/skills` para consultar a lista ou digite `$` e selecione a Skill desejada pelo nome. Também é possível chamar explicitamente a Skill no prompt, como `$energy-economics`. O Codex pode selecionar uma Skill implicitamente pela descrição quando o pedido for pertinente. Se não aparecer, confira se abriu a pasta correta, se o caminho contém exatamente `.agents/skills/<nome>/SKILL.md`, se o YAML inicial está intacto e tente uma nova conversa nesse workspace.

| Skill | Quando usar |
|---|---|
| mathematical-optimization | Formulação LP/MILP, CPLEX, inviabilidade, custos reduzidos, decomposição Benders e desempenho. |
| power-systems-engineering | LinDistFlow, potência ativa/reativa, limites, perdas, tensão, transformadores e validação AC OpenDSS. |
| energy-economics | NPV, WACC, CAPEX, O&M, reposições, arbitragem de BESS, Wind, preço e incentivos. |
| stochastic-modeling | Cenários, 8.760 horas, correlação, probabilidade, sazonalidade, representatividade e SOC. |
| scientific-reviewer | Auditoria independente, revisores, GPI, saturação, figuras, fontes e reprodutibilidade. |

As cinco especialidades não precisam ser chamadas em todos os trabalhos. Cada Skill deve ler somente as seções e os arquivos necessários; processe grandes resultados por resumo programático. Isso reduz contexto desnecessário, mas não garante uma economia fixa de tokens ou de uso. As Skills não alteram o modelo de cobrança do Codex.

## 4. Primeiro prompt recomendado: Wind e BESS

Abra uma conversa no Codex e copie:

```text
$mathematical-optimization $energy-economics

Leia AGENTS.md, CONTEXT.md e ROADMAP.md, depois consulte apenas as funções
pertinentes em code/LI4DER.py e os arquivos de diagnóstico do último run
válido que eu indicar em code/results/. Não leia pastas antigas, a licença,
venv310 ou a rede inteira; não copie perfis de 8760 horas para o contexto.

Investigue por que Wind e BESS não são instalados, distinguindo:
(1) erro na formulação ou no certificado econômico;
(2) restrição elétrica efetiva;
(3) inviabilidade econômica real sob os parâmetros adotados.
Reconcilie os custos e receitas a valor presente, o preço de compra e
venda, o SOC e a eficiência de 95% em cada sentido, os limites de Pmax,
os perfis e a capacidade instalada. Verifique se os limites superiores
de lucro usados para descartar tecnologias são matematicamente válidos.

Preserve os custos e preços atuais. Não force investimento, não mude
a metodologia, não edite o código e não execute a grade completa.
Se faltar informação, indique exatamente os arquivos necessários.
Entregue diagnóstico com evidências, hipóteses ainda não comprovadas,
testes reduzidos recomendados e proposta de correção para aprovação.
Responda em português, de forma direta.
```

Se o diagnóstico apontar para interconexão ou restrições físicas, use `$power-systems-engineering`. Se apontar para agregação temporal, representatividade de preços ou perfis, use `$stochastic-modeling`. Para uma revisão independente após corrigir e testar, use `$scientific-reviewer`. Só autorize a edição do código em um segundo passo, após revisar a proposta.

## 5. Testes rápidos de uso (sem editar o modelo)

Estes são exemplos para verificar a utilização das instruções no seu Codex; não são resultados de simulações já executadas.

- `$mathematical-optimization`: explique como verificar se o certificado de investimento nulo é válido, sem resolver a grade.
- `$power-systems-engineering`: identifique quais saídas AC comprovam tensão e corrente admissíveis e quais faltam.
- `$energy-economics`: derive a condição de lucro de uma arbitragem com eficiência de ida e volta de 90,25%, sem fixar preços artificiais.
- `$stochastic-modeling`: explique a diferença entre 20 dias representativos, 480 horas otimizadas e 8.760 horas ponderadas, verificando as probabilidades na implementação.
- `$scientific-reviewer`: identifique quais afirmações sobre ausência de investimento são sustentadas por resultados e quais exigem testes adicionais.

Avalie se o Codex mobiliza as instruções da Skill correta, distingue fatos de hipóteses, mantém as decisões e cita os arquivos efetivamente examinados. O ZIP foi validado estruturalmente, mas o comportamento da extensão no seu computador não foi testado e não há uma garantia de melhoria quantitativa sem avaliação comparativa.

## 6. Git (opcional)

As Skills são pequenas e podem ser versionadas junto com os arquivos do projeto. Se quiser incluí-las no próximo commit:

```powershell
git status --short -- .agents/skills INSTALACAO.md
git add -- .agents/skills INSTALACAO.md
git diff --cached --stat
```

Se não forem detectadas, confira `git check-ignore -v .agents/skills/mathematical-optimization/SKILL.md`. Não altere as exclusões de resultados, da licença, do ambiente ou da rede original. Esses comandos não fazem commit nem push. Não use `git add .` para esta instalação.

## 7. Fontes e limites

A adaptação toma como base os documentos AGENTS.md, CONTEXT.md, ROADMAP.md e o relatório V2.3 disponíveis no contexto do projeto, incluindo a descrição histórica da V2.4. O script corrente deve sempre ser verificado no repositório antes de concluir qualquer auditoria. As referências em cada Skill apontam para documentação oficial ou literatura técnica (IBM, EPRI, IEEE, EIA, MISO, PNNL, ATB, REopt, SciPy, scikit-learn, Kotzur et al. e COPE). Foram selecionadas para orientar o trabalho, não para justificar uma troca automática dos parâmetros econômicos. Valores ou pontos normativos específicos devem ser conferidos na edição/tabela autorizada antes de reutilização no artigo. Os custos históricos permanecem os registrados no projeto.

Sem acesso aos comentários originais dos revisores, utilize o resumo existente apenas para triagem e solicite a carta original para responder formalmente.
