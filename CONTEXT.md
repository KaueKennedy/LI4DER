# LI4DER — contexto técnico transferido

**Data de referência:** 30/12/2026.  
**Artigo:** *Designing Locational Incentives for DERs*. Pesquisa de mestrado em engenharia elétrica, Université Laval, Québec.  
**Arquivo principal permanente:** `code/LI4DER.py`. **Marco histórico verificado:** revisão denominada V2.4 nos relatórios de 30/12/2026. As pendências da próxima revisão estão no ROADMAP.md. O estado corrente deve acompanhar o Git/working tree, não um número fixo de versão.

## 1. Como interpretar este documento

- **Confirmado — código:** comportamento ou configuração presente na V2.4.
- **Confirmado — execução:** resultado lido dos arquivos do diagnóstico real do usuário ou de relatório de teste identificado.
- **Hipótese:** escolha de modelagem, aproximação de dados ou interpretação científica; não é uma medição do alimentador.
- **Pendente:** requer análise adicional, nova execução ou aprovação. Não declarar como implementado.

Este handoff foi consolidado a partir da conversa, do código V2.4, dos relatórios V2/V2.2/V2.3/V2.4 e dos arquivos internos de `diagnostics_v2_4.zip`. Não contém o texto literal dos revisores. A carta de revisão e o artigo original não estão entre os arquivos retidos para a transferência; pedir cópias ao usuário se for necessário conferir texto, página, figura ou item exato. Nenhum código foi alterado nesta transferência. Os nomes numerados neste documento são exclusivamente identificadores de evidências históricas; não são caminhos permanentes nem instruções para criar novas cópias.

## 2. Objetivo e decisões do usuário

- Substituir a plataforma web original por um script independente, executável localmente, mantendo os nomes e referências das figuras e resultados do artigo tanto quanto possível.
- Revisar primeiro o código e a metodologia, depois o manuscrito. Priorizar Revisor 3, não introduzir trabalho extra não solicitado.
- Considerar quatro fatores LI4DER: Grid, Capacity, Spatial e Environmental. O investidor maximiza lucro/NPV, não GPI diretamente. GPI é avaliação posterior de desempenho.
- Investimento inicial e despesas do DER são privados; remuneração ordinária é receita de mercado; os quatro incentivos são um **fundo público hipotético**. Não é afirmação sobre legislação ou financiamento efetivo em Iowa.
- A energia vendida recebe 100% do preço base, bônus adicional. Não reduzir o preço base para forçar dependência de incentivos. Aceitar saturação da resposta ao peso se os resultados forem iguais.
- PV, Wind e BESS não precisam ser instalados juntos. O solver escolhe capacidades independentes. A ausência de investimento merece diagnóstico, não manipulação de parâmetros.
- Custos financeiros realistas com fontes e horizonte de vida útil, sem repetir toda a grade com diferentes custos. Eficiência BESS aprovada: 95% ao carregar e 95% ao descarregar, 90,25% no ciclo.
- Sem dados de renda do alimentador. A intenção de equidade era elétrica: regiões centrais vs distantes/sensíveis. Não usar urbano/rural ou renda sem evidência. Rótulos atuais Central/Intermediate/Peripheral e vulnerabilidade elétrica.
- Passo final dos pesos 0,25. Começar pequeno, sem explosão combinatória. Três valores de Pmax, executáveis separadamente. Estações devem entrar juntas no planejamento anual com resultados operacionais separados.

## 3. Revisores e mapeamento da revisão

**Fonte:** resumo de R3.1–R3.9 no relatório `Relatorio_LI4DER_v2.pdf` e decisões posteriores na conversa. É uma reconstrução temática, NÃO a transcrição da avaliação. Revisores 1 e 2: conteúdo individual e classificação textual/metodológica ainda precisam da carta original. Não atribuir pedidos específicos sem ela.

| Identificação | Solicitação resumida / tema | Resposta técnica adotada e situação |
|---|---|---|
| Revisor 3, item 1 | Incerteza insuficiente: V1 perturbava 1%; distribuição de cenários e probabilidades | V2: 1.000 dias sintéticos/estação, 10% inicial, redução para 5; a partir da V2.1, quando há 8.760 h, dias históricos conjuntos substituem perturbação sintética; probabilidade pela frequência dos dias do cluster. V2.3 integra quatro estações. Auditar representatividade e extremos; não multiplicar milhares de solves. |
| Revisor 3, item 2 | Redundância entre indicadores e GPI; distinção entre financiamento público e privado | Manter indicadores individuais; consolidar apenas indicadores do mesmo setor com forte correlação orientada e estável na maioria dos conjuntos, pesos iguais internos e entre grupos. Private finance vs public funding. Grade completa ainda pendente. |
| Revisor 3, item 3 | Custos, taxa de desconto, horizonte, fluxo de caixa e receitas realistas | V2: 25 anos, reposições, impostos, residual e AC; V2.3: NPV explícito e capacidade anual comum; V2.4: custos Wind/BESS revisados com fontes. WACC 3,97% é proxy, não estimativa específica por tecnologia/projeto. Preço de exportação ainda precisa auditoria. |
| Revisor 3, item 4 | Equidade espacial e interpretação de vulnerabilidade | Sem dados socioeconômicos, substituição por Central/Intermediate/Peripheral, medida contínua elétrica (impedância/distância e dV/dP); comparação opcional 2/3/4 grupos. Não afirmar equidade social. |
| Revisor 3, item 5 | Física da rede e lucro anômalo | LinDistFlow por fase ancorado em AC, equipamentos reais, remoção preço ×10 e corte de carga penalizado; OpenDSS em todas as horas representativas, Volt-VAR, reotimização se necessário. Verificar por caso. |
| Revisor 3, item 6 | Limite de penetração coerente | 25%, 50% ou sem teto global renovável, sem remover limites elétricos. V2.2: BESS não consumirá o teto PV+Wind, mas respeita conexão física e duração. V2.4 confirmou somente 25%. |
| Revisor 3, item 7 | Incentivo excessivo/windfall | Medir subsídio necessário para NPV zero, recebido e excessivo; WPI, custo público e efeito marginal. No baseline atual o PV já é rentável sem bônus, WPI=1. Não confundir com prova de inutilidade de todos os incentivos. |
| Revisor 3, item 8 | Emissões variáveis conforme geração e demanda | Intensidade média de geração MISO 2022, por hora da estação; comparar importação AC com/sem DER. Fator marginal apenas se fornecido e fundamentado. Fator estático V1 mantido como comparação. |
| Revisor 3, item 9 | Distribuição, correlação, sensibilidade e robustez sazonal | Gini sobre pagamentos incluindo zeros, Pearson/Spearman, bootstrap pareado, diferenças finitas variando um peso. Decisão posterior: quatro estações integradas em cada planejamento, três Pmax, saídas sazonais. |

A correspondência exata dos itens 5, 7 e 9 foi recuperada do relatório V2, não confirmada contra os comentários originais. Revisões puramente textuais e resposta formal a R1/R2 permanecem em aberto.

## 4. Histórico de versões

| Versão | Mudança principal | Evidência / limitação |
|---|---|---|
| Projeto original | Módulos config, data_loader, optimizer, simulation, reporting, visualizer, dashboard_batch, export_grid_from_dss, index e main; interface web | Referência histórica. Não reconstruir módulos sem necessidade. |
| V1 | Consolidação offline, figuras/CSV do artigo, pesos e baseline; extração OpenDSS | CPLEX Community 1000×1000 insuficiente para 230.644 variáveis e 252.397 restrições. Usuário resolveu com Python 3.10 + licença. Lucratividade anômala −USD 5,457 bilhões e NameError math no fluxo AC; correção de import e tamanho dos marcadores foi discutida. Relatório V2 aponta ausência de conexão de subestação no modelo linear e penalidade USD 1 milhão/kWh de corte de carga; não atribuir todo o prejuízo a uma única parcela sem reproduzir. Sweep inicial 0,5 = 81 pontos. |
| V2 | Revisão R3: física por fase, perfis sazonais, 25 anos de caixa, GPI, vulnerabilidade, emissões, validação e Pmax | 12 conjuntos separados (4 estações × 3 Pmax); 625 pesos por conjunto = 7.500 casos. Histórico de 30% do preço como mercado; capacidades ainda acopladas. Teste de fonte usou preços de teste, não os perfis originais do usuário. |
| V2.1 | Correção da ingestão dos quatro CSVs de 8.760 h, alinhamento por dia e estações, validação solar | Erro Nonzero solar generation at night corrigido no perfil solar; baseline real winter com Pmax 25% e 5 cenários: ótimo e AC viável em 8,96 s, porém investimento nulo. |
| V2.2 | Dimensionamento independente, mercado integral, bônus por serviço, Pmax renovável, BESS, diagnóstico econômico, saturação, GPI e eficiência | Com perfil original, PV/Wind/BESS não cobriam custos. Preço original capturado PV 30,56 e Wind 25,66 USD/MWh. Custo equivalente PV 87,50 e Wind 197,94 USD/MWh. Depois foi usado CSV externo de preços sintético vinculado à carga; ainda havia problema de planejar uma única estação. |
| V2.3 | Planejamento estocástico de dois estágios anual (um investimento, despacho por estação/cenário), NPV explícito de 25 anos e certificado anual | 3 conjuntos anuais × 625 = 1.875 casos. Testes HiGHS/AC; PV rentável, Pmax ativo, Wind/BESS zero. Sem Benders. |
| V2.4 | Custos Wind/BESS corrigidos à escala distribuída, 95%/95% BESS, saída separada compra/venda; preserva restante V2.3 | Baseline do usuário com CPLEX acadêmico, 480 estados AC válidos, PV 294,12925 kW; Wind/BESS zero. Razão econômica confirmada nas condições atuais. Não comprova inviabilidade universal. |

## 5. Ambiente local e arquivos

**Windows PowerShell**; local do projeto informado pelo usuário:

```text
C:\Users\KKCOD\OneDrive - Université Laval\Recherche\Article 1 - Designing Locational Incentives for DERs\codes
├── venv310\python.exe
├── cplex_lib\setup.py     # instalação/licença existente; não presumir que setup.py é a licença
├── code\
│   ├── LI4DER.py
│   └── results\                  # cada execução tem um subdiretório próprio
├── reports\
│   └── Relatorio_LI4DER.pdf       # relatório corrente; histórico no Git/arquivos retidos
├── Iowa_Distribution_Test_Systems\
│   └── OpenDSS Model\OpenDSS Model\
│       ├── Master.dss
│       ├── arquivos .dss referenciados (Line, Load, transformers, etc.)
│       ├── perfil_carga_real.csv
│       ├── perfil_eolico_fixo.csv
│       ├── perfil_solar_fixo.csv
│       └── perfil_precos_real.csv
├── AGENTS.md
├── CONTEXT.md
└── ROADMAP.md
```

### Política definitiva de nomes e histórico

O repositório Git/GitHub do usuário é a fonte de controle de versão. Não criar `LI4DER_vX.py`, `CONTEXT_vX.md` ou relatórios com novos sufixos de versão. Edite os arquivos permanentes no lugar. Na migração inicial, se o script atual ainda for numerado, confirme qual arquivo é o principal com `git status` e a árvore local; se o destino estiver livre, renomeie uma única vez com `git mv` (ou renomeie o arquivo não rastreado). Não sobrescreva um `LI4DER.py` já existente. Atualize somente os caminhos/defaults relevantes do script e da documentação; a migração não altera metodologia. Use `git log` / `git show` para recuperar versões, sem trocar a árvore de trabalho desnecessariamente. Não faça push ou operações destrutivas sem autorização.

Nomes permanentes: `code/LI4DER.py`, `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, `reports/Relatorio_LI4DER.pdf` (relatório corrente). Os relatórios históricos já retidos não devem ser apagados. Resultados científicos ficam em `code/results/<run_id>/`, com nomes internos invariáveis e ID de execução por finalidade/data/hora ou hash, não versão manual. Armazenar commit Git, hash de código e inputs, configuração, estado dirty e alterações relevantes para reproduzir. Git controla o código, mas não substitui a preservação de resultados/inputs não rastreados: mantenha o diagnóstico de referência. Não adicionar licença, dados enormes ou ambiente Python ao Git automaticamente. Não fixe a revisão corrente no nome dos arquivos; atualize contexto/roadmap ao revisar.

Python 3.10.11, CPLEX 22.1.1.0, numpy 1.26.4, pandas 2.3.2, scipy 1.15.3, networkx 3.4.2, scikit-learn 1.7.2, OpenDSSDirect.py 0.9.4: versões registradas no diagnóstico V2.4. Dependências adicionais: matplotlib, psutil, threadpoolctl. HiGHS via SciPy é alternativa diagnóstica, não troca automática de solver.

```powershell
$root = 'C:\Users\KKCOD\OneDrive - Université Laval\Recherche\Article 1 - Designing Locational Incentives for DERs\codes'
$python = "$root\venv310\python.exe"
$data = "$root\Iowa_Distribution_Test_Systems\OpenDSS Model\OpenDSS Model"
& $python --version
& $python -c "import cplex; print(cplex.__file__); print(cplex.Cplex().get_version())"
# Apenas se dependências estiverem faltando; preserve o módulo CPLEX licenciado:
& $python -m pip install numpy==1.26.4 pandas==2.3.2 scipy==1.15.3 networkx==3.4.2 scikit-learn==1.7.2 OpenDSSDirect.py==0.9.4 matplotlib psutil threadpoolctl
& $python "$root\code\LI4DER.py" --help
```

Não instalar `pip install cplex` sobre o ambiente licenciado. Não usar Python 3.14. Se ocorrer `argument --data-dir: expected one argument`, conferir se $data/$root foram definidos na mesma sessão. A V2.4 usa CPLEX direto via módulo Python; não necessita a plataforma web da V1.

### Comandos com os nomes permanentes (CLI do marco verificado)

```powershell
$runID = "baseline_$(Get-Date -Format yyyyMMdd_HHmmss)"
$out = "$root\code\results\$runID"
& $python "$root\code\LI4DER.py" --mode baseline --solver cplex --pmax 0.25 --n-scenarios 5 --data-dir $data --output-dir $out
# Diagnóstico econômico sem otimização de investimento:
& $python "$root\code\LI4DER.py" --mode diagnostics --solver cplex --pmax 0.25 --n-scenarios 5 --data-dir $data --output-dir $out
# Sem bônus: uma combinação, mantendo as demais configurações
& $python "$root\code\LI4DER.py" --mode sensitivity --solver cplex --pmax 0.25 --n-scenarios 5 --weights 0 0 0 0 --data-dir $data --output-dir $out
# Arquivar para enviar sem sobrescrever diagnósticos anteriores.
Compress-Archive -Path $out -DestinationPath "$root\code\results\$runID.zip"
```

`--mode baseline`: só pesos 0,25 cada. `--mode sensitivity`: grade; `--limit N` visita N pontos; `--weights GRID CAP SPATIAL ENV` ponto específico. `--weight-step 0.5` grade de 81; 0.25 grade de 625. `--mode figures_only` regenera figuras do conjunto; `--mode aggregate` consolida grades completas com assinatura comum. `--season` em V2.3+ muda só apresentação das figuras, nunca retira estações do planejamento. `--fixed-plan` CSV (`bus,PV_kw,Wind_kw,BESS_kw,BESS_kwh`) é diagnóstico excluído dos casos ótimos. `--no-economic-screen` força solver; `--preserve-extremes` reserva extremos mantendo o número de cenários (use ≥3); `--detail` guarda NPZ de todos os casos (grande). Defaults: seed 42, 3 zonas, 2 threads, 300s limite, até 2 AC retries. `--rerun` não autoriza misturar experimentos.

Guarde $runID/$out para retomar a mesma execução; não gere outro ID ao retomar. Os comandos pressupõem a migração inicial do nome do script, ainda não efetuada neste handoff. Configuração, código, arquivos de rede e entradas processadas têm fingerprints. Use outra pasta se alterar qualquer configuração relevante: `Inputs or code changed. Choose a fresh --output-dir.` Cuidado: arquivos .txt gerados pelo OpenDSS podem entrar na assinatura atual. Se mudar assinatura, investigue, não remova o controle. Para consolidar Pmax .25/.50/unlimited, use o mesmo output-dir para os três com parâmetros idênticos (exceto Pmax) e a mesma base de inputs.

### Artefatos históricos retidos / rastreabilidade (nomes originais, não caminhos de trabalho)

| Arquivo | Identidade / evidência |
|---|---|
| LI4DER_v2.4.py | SHA-256 `9157e9eaba3d5d2ac9a2cb4ea9800bd0f1ff5ffd76f405051860ec5dc6725f55` (confere com experimental_design.json); Library ID libfile_7f73a6aa3aec8191ac747cd25cb8dfb9 |
| diagnostics_v2_4.zip | SHA-256 `3cd525ddeca7593fe64d5e6ff10e5405b8fdd28d8905a8607bf30ff394b1f22a`; Library ID libfile_609f8b8bdbf08191aa18cee6cb41417c |
| Relatorio_LI4DER_v2.4.pdf | Library ID libfile_969dbe1e38b081918032f4ba84fa6103 |
| Relatorio_LI4DER_v2.3.pdf | Library ID libfile_62bf0f5bf24c819198c21abeff705991 |
| Relatorio_LI4DER_v2.2.pdf | Library ID libfile_ae02048cffc08191b7ae67e29ae16d2e |
| Relatorio_LI4DER_v2.pdf | Relatório de R3 inicial; nome do arquivo, ID não necessário. |

Os IDs identificam os arquivos na biblioteca do ChatGPT, não são caminhos utilizáveis automaticamente no VS Code. Use as cópias baixadas/localmente disponíveis. As versões anteriores de código, diagnósticos e anexos foram movidos à lixeira da biblioteca por solicitação do usuário; não presumir que estão acessíveis nem restaurá-los sem solicitação. Preservar os relatórios de todas as revisões.

## 6. Rede, dados e cenários

### Rede elétrica — confirmado V2.4

- Iowa Distribution Test Systems, circuito `240_bus_test_system`, fonte `eq_source_bus`.
- 436 barras elétricas (inclui lados de transformadores), 194 cargas, 1.176,517 kW nominais, 434 locais elegíveis, 906 nós de fase e 764 caminhos de fase. Rede conectada; stubs normalmente abertos excluídos. Não confundir 240 barras do nome do estudo com o número de barras elétricas.
- Py/OpenDSS lê Master.dss e redirects, inclusive transformadores reais. Não repetir a criação artificial dos transformadores da V1.
- LinDistFlow por fase ancorado no caso AC sem DER. Sem relaxação de corte de carga ou sobrecarga. Limites de tensão 0,95–1,05 pu, conexão pelas capacidades ao longo do caminho, fator inversor 1,12. Separação de restrições elétricas conforme necessárias.
- OpenDSS verifica pontos de operação AC após despacho, em todas as estações/cenários. Controle Volt-VAR estacionário categoria B (IEEE 1547-2018, Tabela 8), pontos de tensão [0,92;0,98;1,02;1,08] e Q/kVA [0,44;0;0;−0,44]. Não certifica conformidade dinâmica nem ótimo global AC.

### Perfis e probabilidade

Entrada anual prioritária: quatro CSVs com exatamente 8.760 valores, uma coluna numérica, cabeçalho opcional, alinhamento local CST padrão, Jan 1 00:00, sem dia bissexto. Perfis de carga/geração são normalizados em p.u.; preço USD/MWh convertido para USD/kWh. Não confundir preço de distribuição/consumidor com remuneração de exportação.

| Arquivo | SHA-256 do baseline real |
|---|---|
| perfil_carga_real.csv | 5a2f7ed5c35079388602e3dff41b920c83fc892dad15dcc5d92abc07ff091d64 |
| perfil_solar_fixo.csv | 07f3297a083213694421fec7eb37a266e473bce5a2d4cde51c87e5b9309f2430 |
| perfil_eolico_fixo.csv | 6134be77b7b25967a8b7a6654955a56fea8e802b6706c0ecf6b93e1bacbe0ecc |
| perfil_precos_real.csv | 244cf8cb528051afb64e2d008f342377857d20735f4b11f3a0debbdee7a2fe4f |

Preço atual: perfil externo sintético baseado em carga, média anual ≈105,37 USD/MWh, mínimo 76,4829, máximo 176,7986; não foi observado como LMP nodal. Foi solicitado um preço base de distribuição médio entre residencial/comercial/industrial de Iowa com relação à demanda. A fórmula exata e a fonte da tarifa base do CSV não estão estabelecidas nos artefatos retidos; não atribuir uma fonte sem recuperar documentação. O solver não deve recriar a série a cada execução. O perfil anual atual está alinhado posicionalmente; confirmar ano e origem antes de emparelhar dados observados de mercado.

Sazonalização histórica: inverno 90 dias, primavera 92, verão 92, outono 91. K-means conjunto de carga, solar, wind e preço; seleciona dias históricos reais próximos dos centros. Não há perturbação sintética no modo 8.760; `--uncertainty`/sigma/raw-scenarios aplicam-se ao fallback sintético.
- Probabilidade condicional de um dia representativo k em s = número de dias históricos atribuídos ao cluster / número de dias da estação. Não é a probabilidade de instalar DER.
- Probabilidade anual = condicional × D_s/365. Soma anual = 1; receita diária esperada ponderada por D_s fornece receita anual.
- 5 cenários **por estação** = 20 dias / 480 horas; não 20 planejamentos. 10 cenários = 40 dias / 960 h. Um planejamento integrado por vetor de pesos/Pmax.
- As quatro séries anuais entram no agrupamento, mas somente dias representativos no OPF. Ano estacionário repetido 25 vezes, não há 25 arquivos anuais observados. Sem crescimento, degradação explícita ou variação interanual.
- Fallbacks mantidos: seasonal_profiles.csv, prices.csv, perfis V1 em subpastas de estações, preço de teste explícito. Não usar fallback silencioso na pesquisa final.

## 7. Formulação econômica e LI4DER (confirmado código)

### Planejamento de dois estágios

Primeiro estágio: capacidades não negativas por barra PV_kW, Wind_kW, BESS_kW e BESS_kWh, compartilhadas por todas as estações/cenários. Segundo estágio: despacho renovável/curtailment, carga, descarga, SOC e variáveis auxiliares por hora e cenário. Sem necessidade de instalar todos os equipamentos.

Maximizar:

```text
NPV = - CAPEX_0 - PV(reposições) + PV(valor residual)
      + PV(benefício fiscal da depreciação)
      + PV[(receita mercado + bônus LI4DER - O&M) × (1 - imposto)]
PV(fluxo_t) = fluxo_t / (1 + WACC)^t
Receita anual = Σ_s D_s × Σ_k p(k|s) × Σ_h receita(s,k,h)
```

25 anos, WACC **real** 3,97%, imposto 25,7%, depreciação linear, capacidade fiscal simétrica imediata (hipótese), reposição BESS ano 15, residual proporcional à vida restante ao ano 25. PV e Wind segundo suas vidas. Todos os fluxos em USD reais de 2022. Não comparar CAPEX total diretamente com receita de 1 h: o NPV inclui todo o horizonte; equivalentes horários são diagnósticos derivados do mesmo fluxo financeiro. Separar valor presente público bruto e parcela líquida de imposto do investidor.

### Remuneração

```text
P_net = P_PV + P_Wind + P_discharge - P_charge
Market(h) = price(h) * P_net(h) * Δt
E_eligible = min(P_PV + P_Wind, max(P_net,0)) * Δt
Bonus_i = (0.30 / 4) * w_i * max(price,0) * eligibility_i * E_eligible
Total = Market + Σ Bonus_i
```

Preço em USD/kWh, Δt=1 h. Mercado assinado integral (pode ser negativo), sem desconto. Bonificação não negativa com quatro fatores de elegibilidade [0,1]. A energia injetada oriunda de consumo prévio da rede pela bateria não recebe bônus renovável direto; bateria paga carga e recebe venda integral. **A remuneração de exportação e simetria compra/venda são hipóteses de modelagem**, não condições de contrato comprovadas.

| Fator | Elegibilidade ex ante |
|---|---|
| Grid | Média do proxy marginal positivo de perdas e maior carregamento direto do caminho elétrico, truncada a 1. |
| Capacity | Horas da referência sem DER no percentil 85 de demanda ou acima dentro do cenário (empates incluídos). |
| Spatial | Média da distância elétrica e sensibilidade local dV/dP normalizadas; não renda. |
| Environmental | Intensidade horária regional de carbono dividida pelo máximo comum das estações. |

Os pesos são quatro variáveis independentes [0,1], não uma distribuição probabilística. Todos 1: teto total 30% do preço positivo. Todos 0,25: teto 7,5%; a elegibilidade pode reduzir. Todos zero: mercado integral. Bônus por proxy não é garantia de benefício realizado; medir perdas, carregamento, emissões AC a posteriori. A resposta pode saturar: não forçar variação do investimento.

### Penetração e BESS

Pmax = fração da potência nominal total, apenas PV+Wind:
- 0,25: 294,12925 kW.
- 0,50: 588,2585 kW.
- unlimited: nenhum teto renovável global, mantendo conexão, equipamento e física.
Potências PV+Wind+BESS sujeitas ao envelope da conexão física. BESS de 1–8 h de duração, SOC 10–90%. V2.4: SOC_t = SOC_(t−1) + 0,95 P_charge Δt − P_discharge Δt/0,95. SOC inicial livre e ciclo diário fechado, sem simultaneidade (binárias seletivas quando necessárias); não há transferência de energia entre dias. A duração ótima não é obrigatoriamente 4 h.

### Parâmetros V2.4

| Componente | CAPEX real USD 2022 | O&M/ano | Vida |
|---|---:|---:|---:|
| PV | 1.990/kW | 21/kW | 30 anos |
| Wind pequeno | 7.078,6124/kW | 35/kW | 25 anos |
| BESS potência | 733,9252/kW | 18,3481/kW | 15 anos |
| BESS energia | 422,4299/kWh | 10,5607/kWh | 15 anos |

Antes (V2.3): Wind 6.327/kW, O&M 39/kW; BESS 126,75/kW e 258,70/kWh, O&M 3,16875/kW e 6,4675/kWh, round-trip 85%. A revisão de custo **aumentou** CAPEX por coerência com pequena escala; não reduziu para forçar instalação. Solar preservado.

Wind PNNL: 7.370 USD/kW em 2023 (5 projetos pequenos, 131,2 kW agregados, média 26,24 kW) × CPI-U 292,655/304,702 = 7.078,61 em 2022. O&M 35 típico tratado como proxy real de 2022. Não usar custo de parque eólico de MW para unidade distribuída.

BESS: REopt referência residencial LI-ion genérica, LFP é hipótese de química, não dado de produto específico. CAPEX potência = (489 + 5.926/20)/1,07, energia = 452/1,07. Rateio de custo fixo sobre 20 kW preserva LP sem binária de entrada; subestima fixos para sites menores, superestima para maiores. O&M 2,5% CAPEX/ano, ATB inclui augmentation para manter capacidade; reposição integral 15 anos. Auditar coerência de augmentation/vida útil em eventual revisão, não contar duas vezes sem justificar. Exemplo 20 kW/80 kWh = 48.472,90 USD. Não usar automaticamente referência utilitária 1MW/4MWh (escala distinta).

## 8. Emissões, indicadores e sensibilidade

Emissões: EIA-930 MISO 2022, 96 médias sazonais-horárias por tecnologia, não 8.760 intensidades marginais observadas. Intensidade média ponderada por mix; fator de emissão direto por tecnologia, `other` aproxima gás. Comparação entre importação positiva da subestação com/sem DER via AC, CO2 evitado anual. Sem exportação negativa creditada automaticamente. Opcional `marginal_emissions.csv` (season,hour,kg_co2_kwh,source) ou par hourly_generation_mix.csv / technology_emission_factors.csv com fontes. Fator legado 0,286670 kg/kWh para comparação, não confundir com o modelo variável.

18 indicadores GPI corrigidos, listados por setor (nomes do código):
- Private_finance: Total_Capex, Total_Revenue_Daily, ROI_25y_Pct, LCOE_USD_kWh, Revenue_Volatility.
- Public_funding: Windfall_Profit_Index, Subsidy_Intensity, Incentivized_Carbon_Cost, Private_Investment_Leverage.
- Electrical: Grid_Congestion_Max_Pct, Tech_Losses_Total_kWh, Voltage_Deviation_Avg, Self_Sufficiency_Pct, Peak_Coincidence_Pct.
- Spatial: Spatial_Equity_Pct (alocação por vulnerabilidade elétrica), Revenue_Disparity_Ratio (paridade; razão original separada), Incentive_Gini (inclui barras com zero).
- Environment: CO2_Avoided_Tons_Year.

Agrupamento V2.4: Pearson e Spearman ambos orientados segundo direção de melhoria ≥0,95 em **≥2 dos 3 conjuntos anuais completos**, complete-link (todo par do grupo satisfaz); antes eram ≥7/12. Receita+ROI é candidato, não agrupamento garantido. Normalização min–max com orientação correta. Igual peso interno e entre grupos, sem excluir dados individuais. GPI primário só colunas comuns não constantes; NA excluído e pesos disponíveis renormalizados com cobertura reportada. Invariáveis ficam 50 ou excluídas nos scores legados, não no GPI primário. Um baseline não permite correlação, ranking ou GPI comparativo válido.

Indicadores adicionais LCOE renovável e LCOS BESS separados; pagamentos por barra/zona e serviço; NPV com/sem incentivo para a mesma instalação; subsídio necessário (para NPV zero) e excedente após impostos, PV público bruto e WPI. Um contrafactual sem incentivo **reotimizado** é experimento distinto de retirar bônus do mesmo plano.

Saturação: comparar fingerprint/capacidades por tecnologia/barra, despesas públicas, indicadores AC/despacho. Fronteira Pareto entre política/benefício/custo; diferenças finitas com demais três pesos fixos e bootstrap pareado. A derivada de NPV ou indicador em relação a peso é sensibilidade paramétrica, não multiplicador de Lagrange. Shadow price requer restrição e dual bem definidos (LP ou análise condicional em MILP).

### Quantidade de casos

Grade independente: (1/step + 1)^4. Passo 0,5 = 81; passo 0,25 = 625. V2.3+ são 3 × 625 = 1.875 otimizações anuais para as 3 penetrações (e até 7.500 conjuntos de indicadores sazonais, não 7.500 decisões de investimento). Baseline é uma otimização anual por Pmax; 20 cenários de operação com 5/estação, 480 estados AC. A antiga V2 tinha 12 conjuntos separados = 7.500 decisões; não repetir esse desenho. Os casos de política são salvos individualmente e resultados válidos podem ser reutilizados com mesma assinatura.

## 9. Resultados V2.4 verificados — execução CPLEX do usuário

**Evidência primária:** `diagnostics_v2_4.zip`, prefixo `results_v2_4/annual/pmax_025/`. Caso `cases/G02500_C02500_S02500_E02500/`. Código e hashes de perfis conferidos nos metadados; nenhuma nova otimização executada neste handoff.

Baseline: pesos 0,25 cada, 5 dias/estação, seed 42, 3 zonas, Pmax 25%, CPLEX 22.1.1.0 / Python 3.10.11. Status **Optimal and AC Feasible**, quatro estações, 480 horas AC. Tempos e dimensões do `solver_statistics.json`:

| Métrica | Valor |
|---|---:|
| Tempo do caso (inclui AC) | 38,1645 s |
| Tempo do solve | 21,0794 s |
| Variáveis contínuas | 1.251.656 |
| Binárias | 0 |
| Restrições | 1.459.543 |
| RSS registrada | 898,74 MB |
| Primeiro estágio | 1.736 capacidades |
| Segundo estágio contínuo | 1.249.920 variáveis |
| PV | 294,12925 kW (10 locais) |
| Wind | 0 kW |
| BESS | 0 kW e 0 kWh |
| Pmax | ativo |
| Central / Intermediate / Peripheral | 0 / 267,34354 / 26,78571 kW |

Não declarar MILP com binárias neste baseline: solução LP. Algoritmo admite MILP em casos que necessitam disjunções BESS, e acrescenta restrições elétricas conforme necessário.

| Indicador anual/financeiro | Resultado |
|---|---:|
| CAPEX privado inicial | USD 585.317,21 |
| O&M anual | USD 6.176,71 |
| Receita mercado anual | USD 61.299,78 |
| Bônus público anual | USD 2.634,42 |
| Receita total anual | USD 63.934,20 |
| Caixa operacional líquido anual | USD 47.928,03 |
| NPV com bônus (AC medido) | USD 202.656,78 |
| NPV sem bônus, mesma instalação | USD 171.981,34 |
| IRR sem / com bônus | 6,423% / 6,840% |
| VP público bruto | USD 41.285,92 |
| VP recebido líquido para investidor | USD 30.675,44 |
| Subsídio necessário para NPV zero | 0 |
| Windfall_Profit_Index | 1,0 |
| Energia renovável anual | 522.538,43 kWh |
| LCOE renovável | 78,795 USD/MWh |
| Preço renovável capturado | 117,312 USD/MWh |
| Perdas evitadas anuais | −1.666,21 kWh |
| Carregamento máximo | 83,073% |
| Tensão mínima / máxima | ≈0,995697 / 1,04052 pu |
| CO2 evitado (mix variável) | 265,90 t/ano |
| GPI comparativo | não determinado com 1 caso |

NPV programado 202.656,779657 USD; medido 202.656,779371; diferença −0,000286 USD. `annual_npv_reconciliation.csv` reconcilia custos e benefícios. `primal_audit`: resíduos SOC, simultaneidade, disponibilidade, duração e conexão zero; excesso global ≈5,7e−14 (numérico). Perdas evitadas negativas significam **aumento** de perdas, embora o incentivo Grid seja positivo. Verificar a correspondência entre proxy e benefício efetivo na política, não maquiar a conclusão.

Bônus foram pagos mesmo com NPV sem incentivos positivo na mesma instalação. O WPI=1 não comprova que todas as políticas LI4DER são inúteis; comparar com planejamento reotimizado sem incentivos, localização/despacho observados e custo público. Sem BESS, LCOS é NA; sem capacidade/receita em todas as zonas, paridade pode ser NA.

Estimativa extrapolada do único baseline: 625 × 38,1645 s = 6,63 h por Pmax; 1.875 casos ≈19,88 h sem extrapolar preparação/variação de tempo. **Não é tempo confirmado da grade.** Benders não se justifica pelo baseline atual; outros Pmax/muitos cenários podem mais tarde motivar investigação.

### Por que Wind não foi instalado?

`economic_diagnostics.csv`, diagnósticos sem restrições da rede, por kW e ano (preço atual):
| Métrica | PV histórico | Wind histórico | Wind representativo |
|---|---:|---:|---:|
| Disponibilidade kWh/kW/ano | 1.807,98 | 2.499,93 | 2.169,36 |
| Fator de capacidade | 20,64% | 28,54% | 24,76% |
| Preço capturado USD/MWh | 116,49 | 101,87 | 101,74 |
| Mercado USD/kW/ano | 210,61 | 254,66 | 220,72 |
| Custo equivalente USD/kW/ano | 158,20 | 544,98 | 544,98 |
| Bônus máximo teórico | 63,18 | 76,40 | 66,21 |
| Margem superior após custo | +115,59 | −213,92 | −258,04 |
| Break-even equivalente USD/MWh | 87,50 | 218,00 | 251,21 |

Mesmo a geração de vento por mais horas não paga o custo de pequena eólica sob esses preços. O perfil representativo subestima Wind em aproximadamente 13,22% frente à série anual; isso piora resultado, mas o histórico completo também apresenta margem negativa. Auditar perfil e clustering; não reduzir custo sem fonte. O limite isolado não é prova de inviabilidade para todo arranjo híbrido, contrato ou sistema futuro.

### Por que BESS não foi instalada?

`storage_economic_diagnostics.csv`, LP relaxado isolado sem rede, ciclo diário, dimensionamento de duração 1–8 h:
| Métrica por kW/ano | Histórico 8.760 | Dias representativos |
|---|---:|---:|
| Vendas | 34,01 | 33,74 |
| Compras | 26,48 | 26,26 |
| Margem arbitragem | 7,52 | 7,49 |
| Custo equivalente | 144,43 | 144,43 |
| Margem superior após custo | −136,90 | −136,94 |
| Duração escolhida | 1 h | 1 h |

A arbitragem existe e é lucrativa **antes** de CAPEX/O&M, mas não cobre custos no perfil atual, que tem baixa amplitude intradiária relativa. SOC cíclico diário restringe arbitragem interdia. BESS não recebe remuneração direta de serviços de capacidade/flexibilidade; isso é escopo do modelo, não necessariamente erro algébrico.

**Teste separado documentado no relatório V2.4, não no baseline CPLEX:** HiGHS, plano fixo 5 kW PV + 5 kW Wind + 5 kW/20 kWh BESS, 1 dia/estação, 96/96 AC válidos. Carga anual equivalente 6.147,37 kWh, descarga 5.548,00 (90,25%), compras USD 533,02, vendas USD 666,23, margem BESS USD 133,21; NPV total −31.124,46 USD. Prova que a arbitragem é contabilizada e as três tecnologias podem operar; não demonstra que seriam ótimas.

Certificado em `zero_investment_upper_bounds.json`: limites NPV anuais por kW PV +1.312,74, Wind −3.004,69, BESS −1.594,53; `annual_representative.certified=false`. Certificado sazonal winter=true é diagnóstico isolado, nunca bloqueia planejamento anual. Atalho de sensibilidade só quando todos limites anuais estritamente negativos e no-DER AC viável. Atenção às hipóteses da prova, sobretudo eventuais novas receitas/serviços híbridos: invalide/rederive se mudar o modelo.

### Testes históricos (relatórios, não reexecutados nesta transferência)

- V2.2: Python 3.12/HiGHS/AC, sintaxe 3.10, baseline 5 dias/estação com preço original; 480/480 AC, investimento nulo, 18,04 s; plano fixo 96/96 AC; teste de grade reduzida 16; testes de cargas/bônus e preço negativo.
- V2.3: HiGHS/AC, baseline 1 dia/estação PV 294,13 kW NPV 263.707,88, 96/96 AC; sem incentivos com 5 dias/estação PV 294,13 kW NPV 171.981,34, 480/480 AC; plano fixo NPV −19.445,46; V2.3 e V2.4 baseline não alteram tecnologia escolhida porque apenas PV foi instalado.
- V2.4 teste de desenvolvimento HiGHS: baseline 60,24 s com 480 AC; execução CPLEX real do usuário 38,16 s acima. Não confundir ambientes/testes.
- Não há grade final V2.4 completa, nem resultados confirmados de planejamento com Pmax 50% e unlimited nesta revisão.

## 10. Mapa de código e saídas

Funções no script V2.4: `annual_inputs`, `profiles`, `scenarios`, `network`, `annual_model`, `storage_upper_bound`, `economic_diagnostics`, `redundancy_groups`, `scoring`, `aggregate`, `local_report`, `options`, `main`. Faça busca por nome em vez de depender de linhas fixas.

Estrutura permanente para novas execuções (nomes internos do marco verificado):
```text
code/results/<run_id>/
├── annual/pmax_025/
│   ├── experimental_design.json
│   ├── annual_profile_audit.csv / historical_day_clusters.csv
│   ├── annual_scenario_probabilities.csv / annual_stochastic_scenarios.csv
│   ├── scenario_representativeness.csv / scenario_statistics.json
│   ├── economic_diagnostics.csv / storage_economic_diagnostics.csv
│   ├── financial_parameters.json / parameter_references.csv / unit_costs.csv
│   ├── zero_investment_upper_bounds.json / annual_model_size.json
│   ├── network_audit.json / network_zones.csv / phase_branches.csv
│   ├── remuneration_method.json / bus_service_eligibility.csv
│   ├── case_status.csv / indicators.csv / runtime_estimate.json
│   ├── weight_saturation.csv / marginal_sensitivity.csv
│   ├── GPI_method.json / GPI_weights.csv / GPI_primary_weights.csv
│   ├── pearson_correlation.csv / spearman_correlation.csv
│   ├── cases/G02500_C02500_S02500_E02500/
│   │   ├── solver_statistics.json / status.json / indicators.json
│   │   ├── installed_capacity_by_technology.csv / DER_BUS.png
│   │   ├── annual_cash_flow.csv / annual_npv_reconciliation.csv
│   │   ├── financial_indicators.csv / funding_breakdown.csv
│   │   ├── annual_bus_payments.csv / zone_payments.csv
│   │   ├── seasonal_indicators.csv
│   │   └── winter/ spring/ summer/ autumn/
│   │       ├── AC_validation.csv / AC_violations.csv
│   │       ├── hourly_results.csv / validated_dispatch.csv
│   │       └── phase_results.npz (baseline ou detalhe)
│   └── sources/   # figuras e tabelas com aliases
├── annual/pmax_050/ e annual/pmax_unlimited/ (depois de executar)
└── aggregate/ (depois da grade)
```
Preservar nomes legados `DER_BUS.png`, `LOAD_ZONE.png`, `Figure_05_Dispatch.png`, `Figure_06_Voltage.png`, `Figure_07_Revenue.png`, `Figure_08_Revenue_Share.png`, `3D_Plot_<suffix>.png`, tabela 5 e CSVs correspondentes. Estética deve manter consistência com artigo, sem aumentar marcadores de barras. O sufixo e lista exata de aliases estão em SURFACES/TABLE5_ORDER ou funções de exportação do script; comparar com .tex original antes de editar manuscrito. Não alegar identidade visual pixel a pixel após mudança de nomenclatura e dados.

## 11. Referências científicas utilizadas (rastreabilidade)

Estas são as fontes registradas nos relatórios e no código V2.4, não uma nova pesquisa bibliográfica de dezembro de 2026. Ao citar, conferir título, ano, página e versão local. URLs são referências, não prova de custo contratado em Iowa.

1. PNNL, *Distributed Wind Market Report: 2024 Edition*, PNNL-36057, §§5.1 (p.21, custo) e 5.3 (p.23, O&M). https://www.pnnl.gov/main/publications/external/technical_reports/PNNL-36057.pdf
2. BLS, CPI-U historical tables, Março 2024, índices anuais p.5. https://www.bls.gov/cpi/tables/supplemental-files/historical-cpi-u-202403.pdf
3. NREL, *The REopt Web Tool User Manual*, seção 11.1, pp.162–163, dados residenciais, conversão CPI 1,07. https://reopt.nrel.gov/tool/reopt-user-manual.pdf
4. NREL/NLR, ATB 2024, *Commercial Battery Storage*, custo, O&M e vida de referência. https://atb.nlr.gov/electricity/2024/commercial_battery_storage
5. NREL/NLR, ATB 2024, *Commercial PV*, proxy custo DC 2022, DC/AC unitário. https://atb.nlr.gov/electricity/2024/commercial_pv
6. NREL, *2022 Cost of Wind Energy Review*, NREL/TP-5000-88335, p.70, proxy de vida/finanças. https://docs.nlr.gov/docs/fy24osti/88335.pdf#page=70
7. PNNL-36156 (2024), tabela 2, bateria 1MW/4MWh; 4,59 USD/kW/ano O&M, comparação de outra escala **não adotada**. https://www.pnnl.gov/main/publications/external/technical_reports/PNNL-36156.pdf
8. EIA-930, MISO 2022, arquivos de balanceamento horários: https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2022_Jan_Jun.csv e https://www.eia.gov/electricity/gridmonitor/sixMonthFiles/EIA930_BALANCE_2022_Jul_Dec.csv
9. EIA, fatores CO2 por combustível: https://www.eia.gov/tools/faqs/faq.php?id=74&t=11
10. IEEE Std 1547-2018, Tabela 8, Volt-VAR Category B (regime estacionário).

Pendente na próxima revisão: fonte verificável de preço horário e regra de remuneração/exportação aplicável a DER de pequena escala; eventual política de serviços de flexibilidade e capacidade, sem alegar disponibilidade de mercado. Não confundir preços atacadistas MISO, tarifas EIA, LMP nodal e receita efetiva de DER. Consulte o ROADMAP.

