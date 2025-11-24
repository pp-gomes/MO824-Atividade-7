# CVRP Heuristics & Tabu Search

Repositório com a implementação de heurísticas e metaheurística para o **Problema de Roteamento de Veículos Capacitado (CVRP)**, utilizado em trabalhos da disciplina de Pesquisa Operacional (MO824/MC859).

O projeto resolve instâncias clássicas da **CVRPLIB** (família X-nXXX-kYY) utilizando:

- Heurística de **Savings** (Clarke & Wright)
- Heurística de **Inserção sequencial de menor custo**
- Heurística **Route-first, Cluster-second (RFCS)**  
  (tour gigante + split com programação dinâmica)
- **Busca Tabu** com:
  - movimentos de recolocação e troca
  - **intensificação** (reinício a partir da melhor solução)
  - **diversificação** (perturbação guiada por frequência de arestas)

Os resultados (custos, número de veículos e tempo) são exportados em formato tabular e gráfico para apoiar a análise no relatório.

---

## Estrutura do projeto

De acordo com o print (pasta raiz do repositório):

```text
.
├─ resultados/        # arquivos gerados automaticamente (csv, xlsx, figuras, tabela LaTeX, ...)
├─ vrp_instances/     # instâncias .vrp no formato TSPLIB/CVRPLIB
└─ cvrp_solvers.py    # código principal com heurísticas + busca tabu
````

### `vrp_instances/`

Contém as instâncias do CVRP usadas nos experimentos:

* `instance1.vrp` → X-n101-k25
* `instance2.vrp` → X-n204-k19
* `instance3.vrp` → X-n303-k21
* `instance4.vrp` → X-n401-k29
* `instance5.vrp` → X-n502-k39
* `instance6.vrp` → X-n613-k62
* `instance7.vrp` → X-n701-k44 / X-n801-k40 (dependendo de como você nomeou)

O formato segue o padrão TSPLIB/CVRPLIB: seções `NODE_COORD_SECTION`, `DEMAND_SECTION` e `DEPOT_SECTION`, com distâncias Euclidianas arredondadas.

### `resultados/`

Gerado automaticamente ao rodar o script. Contém, por exemplo:

* `resultados_cvrp.csv`
* `resultados_cvrp.xlsx`
* `tabela_resultados.tex` (tabela pronta pra LaTeX)
* `custos_por_instancia.png`
* `veiculos_por_instancia.png`
* `tempo_tabu_por_instancia.png`

Esses arquivos são usados na parte de **Resultados** e **Discussão** do relatório.

---

## Requisitos

* Python 3.8+
* Pacotes Python:

  * `pandas`
  * `matplotlib`
  * `openpyxl` (para exportar Excel)

Instalação rápida:

```bash
pip install pandas matplotlib openpyxl
```

---

## Como executar

1. **Clonar o repositório** (ou baixar o ZIP) e entrar na pasta:

   ```bash
   git clone https://github.com/SEU-USUARIO/SEU-REPO.git
   cd SEU-REPO
   ```

2. **Garantir que as instâncias estão em `vrp_instances/`**, por exemplo:

   ```text
   vrp_instances/
     ├─ instance1.vrp
     ├─ instance2.vrp
     ├─ ...
   ```

3. **Conferir os caminhos das instâncias** dentro do arquivo `cvrp_solvers.py`.

   No fim do arquivo existe um bloco semelhante a:

   ```python
   if __name__ == "__main__":
       TIME_LIMIT = 60.0
       SEED = 0

       paths = [
           "vrp_instances/instance1.vrp",
           "vrp_instances/instance2.vrp",
           "vrp_instances/instance3.vrp",
           "vrp_instances/instance4.vrp",
           "vrp_instances/instance5.vrp",
           "vrp_instances/instance6.vrp",
           "vrp_instances/instance7.vrp",
       ]
   ```

   Ajuste os nomes/caminhos se necessário.

4. **Rodar o script:**

   ```bash
   python cvrp_solvers.py
   ```

   Para cada instância, o programa:

   * lê a instância TSPLIB;
   * roda as heurísticas de Savings, Inserção e RFCS;
   * escolhe a melhor delas como solução inicial;
   * roda a Busca Tabu (com intensificação + diversificação);
   * imprime os resultados no terminal;
   * salva os resultados na pasta `resultados/`.

---

## Saída esperada

Ao final da execução, além do log no terminal, a pasta `resultados/` deve conter:

* **Tabelas**

  * `resultados_cvrp.csv`
  * `resultados_cvrp.xlsx`
  * `tabela_resultados.tex` – pode ser usada diretamente no relatório em LaTeX via:

    ```latex
    \input{resultados/tabela_resultados.tex}
    ```

* **Gráficos**

  * `custos_por_instancia.png` – custo total por instância e método
  * `veiculos_por_instancia.png` – número de veículos por instância e método
  * `tempo_tabu_por_instancia.png` – tempo da Busca Tabu por instância

Esses arquivos são exatamente os usados nas seções de **Resultados** e **Discussão** do trabalho.

---

## Detalhes de implementação

* Distâncias calculadas como:
  [
  d(i,j) = \left\lfloor \sqrt{(x_i - x_j)^2 + (y_i - y_j)^2} + 0.5 \right\rfloor
  ]
* Representação:

  * instância: classe `CVRPInstance` (coordenadas, demandas, capacidade);
  * solução: lista de rotas, sendo cada rota um vetor do tipo `[0, i_1, i_2, ..., 0]`.
* Movimentos da Busca Tabu:

  * `relocate`: move cliente de uma rota para outra posição (mesma ou outra rota);
  * `swap`: troca dois clientes entre rotas (ou na mesma rota).
* Estratégias de busca:

  * lista tabu com tenure aleatório dentro de um intervalo;
  * critério de aspiração (aceita movimento tabu se melhorar o melhor custo global);
  * intensificação e diversificação configuráveis via parâmetros.

---

## Como adaptar

* **Novas instâncias**: basta colocar os arquivos `.vrp` em `vrp_instances/` e adicionar o caminho à lista `paths` em `cvrp_solvers.py`.
* **Tempo máximo por instância**: altere a variável `TIME_LIMIT` no bloco principal.
* **Parâmetros da Busca Tabu**: dentro da chamada `tabu_search(...)` é possível ajustar:

  * `max_iter`
  * `max_moves_per_iter`
  * intervalo de `tabu_tenure`
  * frequência de intensificação/diversificação

---

## Referências

* Cordeau, J.-F., Laporte, G., Savelsbergh, M. W. P., Vigo, D.
  **“Vehicle Routing”**, em *Handbooks in Operations Research and Management Science*, vol. 14, 2007.
* Uchoa, E. et al. **New benchmark instances for the Capacitated Vehicle Routing Problem** (CVRPLIB).
