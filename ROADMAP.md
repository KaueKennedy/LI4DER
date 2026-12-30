# LI4DER — roteiro de desenvolvimento e conclusão da revisão

**Referência histórica inicial:** revisão V2.4, diagnóstico CPLEX real de 30/12/2026. Leia AGENTS.md e as seções necessárias do CONTEXT.md.  
**Status inicial:** planejamento/handoff, próxima revisão ainda não implementada. Atualize o status e as caixas de tarefas conforme o trabalho confirmado; não execute automaticamente a grade final. O arquivo principal permanente é `code/LI4DER.py`; histórico via Git/GitHub, sem arquivos numerados.

## 1. Diagnóstico atual: o que sabemos e o que não sabemos

| Tema | Confirmação atual | Questão ainda aberta |
|---|---|---|
| Planejamento | V2.4 otimiza um investimento considerando quatro estações e 25 anos. | Robustez de dias representativos e de ano estacionário repetido. |
| PV | 294,12925 kW, Pmax ativo, NPV positivo, AC viável. | Se a localização ou benefícios mudam com pesos zero, máximos e Pmax mais alto. |
| Wind | Custo equivalente 544,98 USD/kW/ano; mercado histórico 254,66; margem negativa mesmo com bônus máximo. | Representatividade do perfil e condições reais de venda; não há evidência de uma restrição que proíba Wind. |
| BESS | Arbitragem líquida 7,52 USD/kW/ano no histórico vs custo 144,43; teste fixo comprova compra/venda e 90,25% de ciclo. | Perfil sintético suaviza preços? SOC diário perde valor entre dias? Serviços de flexibilidade remuneráveis? |
| Preço | CSV atual externo dependente da carga, média ~105,37 USD/MWh; não é LMP real observado. | Origem exata da tarifa sintética; preços efetivos de compra/exportação e volatilidade em Iowa. |
| Política | Bônus adicional ao mercado, elegibilidade ex ante e limite 30%. | Pagamento por resultados reais e não duplicados; distinção entre incentivo público e benefício privado. |
| Grid | Perdas anuais aumentaram 1.666,21 kWh no baseline; mesmo assim Grid paga bônus. | Verificar se proxy reflete corretamente serviço prestado; não alegar que benefício foi sempre positivo. |
| GPI/saturação | Um caso ótimo não permite conclusão sobre saturação ou redundância. | Grades completas e evidência robusta, não alterar pesos para fabricar diferenças. |
| Computação | CPLEX 38,16s/caso, 480 AC, memória registrada 898,74 MB. | Custo da grade, Pmax alto e 10–15 cenários; decomposição só se necessário. |

**Hipótese principal a testar:** a não instalação de Wind/BESS pode ser economicamente correta dadas as condições V2.4. Não há evidência suficiente para declarar erro de implementação nem para afirmar inviabilidade absoluta. Não usar como critério de sucesso “instalar todas as tecnologias”.

## 2. Etapa 0 — congelar referência e reproduzir

- [ ] Abrir pasta `codes` como workspace do VS Code, manter os três Markdown na raiz.
- [ ] Confirmar `code/LI4DER.py`, relatórios, diagnóstico de referência e quatro perfis locais. Se nome legado, migrar uma única vez conforme CONTEXT.md. Conferir status, diff, commit e hashes; diferenças posteriores à referência são esperadas, não descartar alterações legítimas.
- [ ] Verificar Python 3.10 e CPLEX licenciado (não reinstalar).
- [ ] Ler o código atual: balanço de potência, sinais da receita, unidade dos preços, NPV/reconciliação, condições do certificado, função de SOC, Pmax, elegibilidade dos serviços, restrições e AC.
- [ ] Reproduzir baseline V2.4 em diretório novo *se* necessário para testar mudanças locais. Usar diagnóstico já existente como referência se não for necessário duplicar execução.
- [ ] Editar o mesmo `code/LI4DER.py` somente após autorização da implementação; manter referência histórica pelo Git e pelo diagnóstico preservado. Registrar commit/estado dirty e revisar diff. Não criar cópias numeradas.

**Aceite:** identificar origem de cada arquivo e alcançar resultados consistentes com a referência (diferenças numéricas documentadas, não exigir fingerprint idêntico sob empate de ótimos). Caso de referência: PV 294,12925 kW, NPV 202.656,78, 480 estados AC validáveis, Wind/BESS zero. Não modificar entradas para “passar” o teste.

## 3. Etapa 1 — auditar preço e receita antes de alterar a função objetivo

Prioridade científica alta. Atualmente o preço externo foi construído a partir de carga e tarifa média, sem evidência de que o DER receba esse mesmo valor ao exportar.

### 1A. Recuperar evidência de mercado

- [ ] Recuperar série original, fórmula de preço dependente da demanda, fonte e ano da tarifa base. Se não houver registro, marcar como hipótese não rastreada.
- [ ] Pesquisar fontes primárias de Iowa/MISO: preços horários day-ahead (ou real-time, escolha justificada), hub/nó representativo documentado, EIA tarifas residenciais/comerciais/industriais e regras de exportação/interconexão. Não misturar preço de varejo e atacado.
- [ ] Verificar alinhamento temporal e compatibilidade de ano: série de carga/vento/solar com ano desconhecido não deve ser apresentada como observação coincidente com LMP de outro ano. Pode usar ano/mix proxy explicitamente identificado; não inventar timestamp. Para série observada use tratamento claro de UTC/CST/DST, hora iniciando/terminando, 8.760 horas, negativos e faltantes.
- [ ] Converter moeda e ano-base com fonte; preço USD/MWh convertido uma vez para USD/kWh; não multiplicar por 10 nem normalizar amplitude artificialmente.

Candidatos de fonte para pesquisar (ainda não validados para a próxima revisão): MISO Market Reports e EIA Electricity Data Browser / Form EIA-861M, mais documentação de remuneração aplicável ao DER. Obter a tabela/arquivo real e registrar URL, data, ponto de mercado, ano, tipo de preço, tratamento e licenças. O fato de um hub publicar LMP não significa que esta rede de teste tenha essa tarifa.

### 1B. Testes econômicos fora do OPF

- [ ] Hospedar preços como CSV externo, sem gerar a cada solve; conservar V2.4 e criar versão candidata separada com metadados. Pedir ao usuário autorização para trocar a entrada oficial.
- [ ] Comparar séries: média, quantis, min/max, amplitude diária, preço capturado pelas tecnologias, duração de preço negativo e covariância solar/vento/preço/demanda.
- [ ] Recalcular Wind/PV por kW em 8.760 horas. Calcular break-even consistente com caixa de 25 anos.
- [ ] Testar BESS de 1 kW com durações 1/2/4/8h em LP isolado, mesmas eficiências e custos. Resolver com SOC diário e, para comparação diagnóstica, cronologia anual com SOC interdia e fronteira anual. Exportar compras, vendas, energia, perdas, ciclos equivalentes, margem bruta e NPV.
- [ ] Se aprender que compra e venda têm tarifas distintas, modelar explicitamente a hipótese. Se o usuário decidir manter preço simétrico, registrar como experimento hipotético. Não introduzir tarifa de varejo integral para exportação sem fundamento.

**Aceite:** série rastreável, resultados dos diagnósticos reproduzíveis, diferença entre preço observável e remunerável explicitada. O resultado pode continuar sem Wind/BESS.

## 4. Etapa 2 — melhorar representatividade sem inflar a grade

- [ ] Manter quatro séries conjuntas, dias cronológicos de origem e probabilidades. Testar 5 e 10 dias por estação, com e sem `--preserve-extremes`, separadamente; 15 só se necessário.
- [ ] Comparar geração anual/capacity factor, produtos energia×preço, carga/pico, variação diária, wind/solar preço capturado, preço e volatilidade, massa de probabilidade, extremos e erros.
- [ ] V2.4 Wind representativo subestima produção histórica em 13,22%; auditar por estação (spring/summer sobretudo). Ajustar features/escala ou estratégia de agrupamento só se evidência de melhor representatividade; não escolher clusters para aumentar lucratividade.
- [ ] Testar blocos de múltiplos dias ou transições ligadas entre dias representativos apenas se o diagnóstico de SOC interdia/volatilidade mostrar efeito relevante. Nunca concatenar medoids sem respeitar ordem/ligação e probabilidades.
- [ ] Se usar SOC entre dias: assegurar limites em cada ocorrência, conservação de energia, ausência de ciclos artificiais com peso estatístico, SOC terminal anual consistente, cronologia/representatividade e fronteiras de cenário coerentes com dois estágios.
- [ ] Comparar runtime e memória. Manter o menor número de cenários que represente razoavelmente os indicadores; declarar erros residuais.

**Aceite proposto:** probabilidade anual 1; 8.760 h equivalentes; nenhum pico de carga relevante omitido sem documentação; erro de geração/preço capturado relatado, com escolha de número de cenários baseada na comparação e não em meta artificial. Tolerâncias numéricas específicas devem ser acordadas antes de marcar teste como aprovado.

## 5. Etapa 3 — investigar remuneração BESS e serviços de rede

Esta etapa é **condicional** à evidência das etapas anteriores e aprovação do pesquisador. O objetivo não é inventar receita adicional para tornar BESS rentável.

- [ ] Confirmar no código que `P_net=PV+Wind+Discharge−Charge` é remunerado assinado e que a compra/venda não foi omitida. O teste fixo V2.4 já confirma funcionamento no caso testado.
- [ ] Reavaliar serviço Capacity, Grid e Spatial para armazenamento: ele pode reduzir pico, aliviar equipamento ou permitir renovável; isto não é equivalente a venda de kWh renovável.
- [ ] Se houver proposta de remuneração de serviço, definir **unidade, elegibilidade, contrafactual AC, preço/limite, disponibilidade, período e fonte**, além da interação com o bônus renovável. Exemplo conceitual: kW de redução de pico efetivamente entregue, não kWh de descarga indiscriminadamente. Não implementar taxa monetária sem fonte/decisão explícita.
- [ ] Separar receita privada de arbitragem, remuneração por capacidade/flexibilidade verificada e incentivo público; impedir dupla contagem de mesma energia, mesmos serviços e benefícios. Emissões de carga e descarga devem ser avaliadas por importação da subestação e intensidade horária; não chamar energia comprada de renovável.
- [ ] Auditar possível efeito do BESS híbrido em restrições de PV/Wind e qualidade de tensão. Certificado econômico antigo deve ser rederivado ou desativado quando novos serviços/receitas ou interações mudarem sua validade.
- [ ] Revisar se proxy Grid corresponde a perdas/carregamento efetivos. O aumento de perdas observado no baseline exige transparência; não alterar metodologia de elegibilidade sem decisão do usuário.
- [ ] Auditar custos do armazenamento (augmentation O&M, ciclos/degradação, reposição, residual e custos fixos por escala), manter V2.4 enquanto não houver mudança fundamentada. Considerar efeito real da remuneração e não suprimir despesas.

**Aceite:** balanço financeiro/energético e limites físicos preservados, serviço adicional verificável e rastreável, nenhum pagamento indevido por rede→BESS→rede. Se não houver fonte adequada, conservar regra atual e declarar limitação.

## 6. Etapa 4 — implementação controlada no arquivo principal

Depois de acordadas as mudanças:

1. Alterar apenas funções/inputs necessários, preservando CLI e artefatos históricos.
2. Usar flags ou perfis externos explícitos para separar referência e experimento. Preservar o baseline V2.4 para teste de regressão; não alterar custo e preço simultaneamente sem isolar efeitos.
3. Garantir consistência da função objetivo e dos indicadores com NPV medido AC, inclusive valores antes/depois de impostos, compras e vendas, reposições, residual.
4. Preservar operação anual compartilhada, limites Pmax, armazenamento independente e parâmetros financeiros aprovados.
5. Documentar modelo matemático atualizado e arquivo de fontes/metadata. Código e comentários em inglês. Atualizar `reports/Relatorio_LI4DER.pdf` em português e as seções pertinentes dos Markdown; preservar o histórico via Git e artefatos de execução.
6. Invalidar ou rederivar certificado de investimento nulo conforme mudanças, e testar comparação com `--no-economic-screen`.
7. Preservar coerência de arquivos/figuras de artigo; atualizar apenas rótulos cientificamente incorretos, registrando aliases.

### Matriz mínima de testes

| Teste | Esperado / o que verificar |
|---|---|
| Sintaxe/imports | Python 3.10, CPLEX existente, OpenDSS; não instalar outra edição. |
| Unitário financeiro | NPV calculado independentemente para CAPEX, O&M, impostos, reposição, residual; moeda e unidades corretas. |
| Preços positivos/negativos | Compra deduz, venda adiciona receita ao preço assinado, bônus não negativo e limitado. |
| BESS isolado com preços sintéticos extremos (apenas teste) | Compra baixa/vende alta, SOC e eficiência 95/95, sem simultaneidade, BESS não ganha incentivo renovável por descarregar energia comprada. Não usar perfil de teste em resultados do artigo. |
| Plano fixo PV/Wind/BESS | Operação real das três tecnologias, validar AC, custos e receitas, 96 h se 1 dia/estação. Não classificar como ótimo. |
| 1 dia/estação | Modelo anual monta, 96 h AC, probabilidades e caixa. É smoke test, não resultado final. |
| 5 dias/estação Pmax .25, pesos .25 | Comparar 480 h AC, NPV, capacidades e indicadores vs V2.4; diferenças justificadas por mudanças. |
| 5 dias, pesos 0/1 | Mercado independente do bônus, nenhum mínimo de investimento, pagamentos e certificado. |
| 5 vs 10 dias | Representatividade, decisão/NPV/volatilidade e tempo. |
| Pmax .50/unlimited | Fisicamente viável; teto global correto; BESS não conta em Pmax renovável. |
| Regressão de saídas | CSVs, figuras, checkpoints, status válido/inválido, GPI NA quando indefinido. |
| Grade reduzida | Passo 0,5 ou limite de poucos casos em pasta separada; agregação apenas de conjunto completo e compatível. |

**Aceite:** resultados reproduzíveis, AC convergente e dentro de tolerâncias configuradas, sem sobrecarga, violações físicas ou NPV não reconciliado. Resíduo NPV no baseline V2.4 ≈0,000286 USD; estabelecer tolerância relativa/absoluta defensável conforme tamanho do modelo e validação, reportar erro. Um resultado ótimo com zero instalação é aceitável.

### Comandos de teste (após editar o script permanente e verificar --help)

```powershell
$root = 'C:\Users\KKCOD\OneDrive - Université Laval\Recherche\Article 1 - Designing Locational Incentives for DERs\codes'
$python = "$root\venv310\python.exe"
$data = "$root\Iowa_Distribution_Test_Systems\OpenDSS Model\OpenDSS Model"
$script = "$root\code\LI4DER.py"
& $python -m py_compile $script
& $python $script --help
# Smoke (configuração diferente, execução separada)
$stamp = Get-Date -Format yyyyMMdd_HHmmss
& $python $script --mode baseline --solver cplex --pmax 0.25 --n-scenarios 1 --data-dir $data --output-dir "$root\code\results\smoke_$stamp"
# Diagnóstico antes de planejamento com 5 dias
$runID = "test_$stamp"
$out = "$root\code\results\$runID"
& $python $script --mode diagnostics --solver cplex --pmax 0.25 --n-scenarios 5 --data-dir $data --output-dir $out
& $python $script --mode baseline --solver cplex --pmax 0.25 --n-scenarios 5 --data-dir $data --output-dir $out
& $python $script --mode sensitivity --solver cplex --pmax 0.25 --n-scenarios 5 --weights 0 0 0 0 --data-dir $data --output-dir $out
& $python $script --mode sensitivity --solver cplex --pmax 0.25 --n-scenarios 5 --weights 1 1 1 1 --data-dir $data --output-dir $out
Compress-Archive -Path $out -DestinationPath "$root\code\results\$runID.zip"
```

Esses comandos pressupõem preservação da CLI verificada. Se a implementação acrescentar flags, atualizar antes de entregar. Guarde os IDs de execução para retomar sem misturar configurações. Registre commit, estado dirty, hash e condições de teste. Para `--preserve-extremes`, `--no-economic-screen`, plano fixo, passo diferente ou n_scenarios diferente, usar output-dir separado. Não reutilizar um diretório com fingerprint incompatível.

## 7. Etapa 5 — desempenho e Benders (somente se necessário)

- [ ] Medir construção do modelo, solve, validação AC, memória e gravação; distinguir gargalo de solver do I/O. Avaliar 5 vs 10 cenários e Pmax acima de .25.
- [ ] Manter matriz esparsa, modelo reutilizável, restrições elétricas separadas, binárias seletivas, caches e retomada. Evitar NPZ em todos os casos se não necessário.
- [ ] Estimar tempo da grade a partir de vários casos representativos, não de um único baseline. Se desempenho aceitável, **não implementar Benders**.
- [ ] Se necessário e autorizado, desenhar mestre com capacidades PV, Wind, BESS kW/kWh e variável de valor de recourse; subproblemas por dia/estação com capacidades fixadas. Passar cortes de viabilidade/otimalidade baseados nos duais de subproblemas LP, mantendo pesos anuais e desconto financeiro. Não colocar horário/despacho no mestre sem motivo estrutural: mestre é investimento compartilhado.
- [ ] Caso haja binárias no recourse (exclusão de simultaneidade), não aplicar cortes LP clássicos cegamente a um MILP; avaliar relaxação exata sob condições verificadas ou método integer/logic-based Benders. Validação AC continua externa.
- [ ] Validar contra monolítico em casos pequenos: NPV, factibilidade, gap, limites inferior/superior, tempos. Não sacrificar corretude para ganhar velocidade.

## 8. Etapa 6 — campanha final, depois de autorização

Congelar a versão aprovada, dados, preços externos, fontes, seed, número de cenários e demais parâmetros. Executar separadamente **três** Pmax; cada otimização integra quatro estações. Passo 0,25, 625 pesos/Pmax, total 1.875 casos anuais. Não usar 12 conjuntos sazonais independentes. Se quiser teste de 81 combinações, usar passo 0,5 e output novo; não trocar na pasta da grade 0,25.

Exemplo PowerShell (apenas após aprovação, com n=5 ilustrativo a substituir pela escolha validada):

```powershell
$runID = "final_$(Get-Date -Format yyyyMMdd_HHmmss)"
$outFinal = "$root\code\results\$runID"
foreach ($pmax in @('0.25','0.50','unlimited')) {
    & $python $script --mode sensitivity --solver cplex --pmax $pmax --n-scenarios 5 --weight-step 0.25 --data-dir $data --output-dir $outFinal
    if ($LASTEXITCODE -ne 0) { throw "Run failed for Pmax $pmax" }
}
& $python $script --mode aggregate --output-dir $outFinal
Compress-Archive -Path $outFinal -DestinationPath "$root\code\results\$runID.zip"
```

É possível executar cada Pmax manualmente. Persistência/checkpoint deve permitir retomar sem repetir casos válidos. Conferir `case_status.csv`, completude e assinatura comum antes de agregar. Se output muito grande, compactar apenas diagnóstico necessário para compartilhamento (nunca excluir a referência local).

## 9. Etapa 7 — artigo e resposta aos revisores

- [ ] Solicitar a versão original/atual da carta dos Revisores 1, 2 e 3 e o manuscrito .tex/PDF. Listar revisões textuais vs código exatamente como `Revisor 3, item 4` etc., sem inventar texto.
- [ ] Vincular cada revisão aprovada a mudança de código, hipótese, teste, tabela/figura e seção do artigo. Incorporar apenas mudanças solicitadas/aceitas.
- [ ] Reportar efeitos de Pmax, quatro estações, pesos e perfil; se houver saturação, declarar ponto de saturação, padrão de localização e custo público. Diferenças finitas não são shadow price.
- [ ] Calcular GPI após grade: Pearson e Spearman orientados, grupo apenas correlação estável na maioria de 3 conjuntos e mesmo setor; conservar indicadores originais, dados, pesos/normalização, NA. Publicar comparabilidade e cobertura.
- [ ] Comparar cenário sem incentivo reotimizado vs com incentivo, e distinguir NPV do mesmo plano sem bônus. Quantificar benefício AC vs custo público; não ocultar perdas crescentes, windfall ou ausência de investimento.
- [ ] Atualizar figuras e tabelas com nomes/aliases coerentes com o artigo; retirar termos de renda/urbanização sem dados socioeconômicos. Relatar fontes, escala, ano monetário e incertezas.
- [ ] Entregar o código principal atualizado, relatório PDF em português, CSVs, figuras e instruções/ZIP de reprodução. Registrar commit e assinatura da execução; não gerar scripts numerados. Não alegar aprovação dos revisores antes do retorno formal.

## 10. Ordem recomendada para o primeiro trabalho no Codex

**Primeira tarefa:** ler estes documentos, conferir arquivos locais, analisar o diagnóstico V2.4 e o código sem editar. Definir se há efetivo erro de cálculo de lucro de Wind/BESS. Se não houver, apresentar plano curto para auditoria de preços e representatividade, com fontes e testes econômicos. Pedir aprovação das mudanças metodológicas específicas.

A decisão mais importante pendente é qual remuneração externa é defensável para DER de pequena escala na rede Iowa. A próxima revisão não deve prometer instalação de Wind ou BESS sem fundamento econômico. A ausência de instalação, devidamente demonstrada, também é um resultado científico.
