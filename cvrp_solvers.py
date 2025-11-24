
from __future__ import annotations

from dataclasses import dataclass
from math import sqrt, floor
from typing import List, Tuple, Dict, Optional
import random
import time
import os
import pandas as pd
import matplotlib.pyplot as plt

# ================================================================
#  Estruturas básicas
# ================================================================

@dataclass
class CVRPInstance:
    name: str
    capacity: int
    coords: List[Tuple[float, float]]  # índice 0 = depósito
    demand: List[int]                  # índice 0 = depósito
    depot: int = 0

    @property
    def n_customers(self) -> int:
        return len(self.coords) - 1

    def dist(self, i: int, j: int) -> int:
        """Distância Euclidiana arredondada (TSPLIB/VRP)."""
        xi, yi = self.coords[i]
        xj, yj = self.coords[j]
        return int(floor(sqrt((xi - xj) ** 2 + (yi - yj) ** 2) + 0.5))


Route = List[int]          # sequência incluindo depósito 0 no início e fim
Solution = List[Route]     # lista de rotas


def route_demand(inst: CVRPInstance, route: Route) -> int:
    return sum(inst.demand[i] for i in route if i != inst.depot)


def route_cost(inst: CVRPInstance, route: Route) -> int:
    return sum(inst.dist(route[i], route[i + 1]) for i in range(len(route) - 1))


def solution_cost(inst: CVRPInstance, sol: Solution) -> int:
    return sum(route_cost(inst, r) for r in sol)


def all_customers(inst: CVRPInstance) -> List[int]:
    return list(range(1, inst.n_customers + 1))


# ================================================================
#  Leitura de instâncias TSPLIB / CVRPLIB (.vrp)
# ================================================================

def parse_tsplib_cvrp(path: str) -> CVRPInstance:
    """Lê um arquivo .vrp (CVRPLIB / TSPLIB padrão).

    - Lê NAME, CAPACITY, NODE_COORD_SECTION, DEMAND_SECTION, DEPOT_SECTION.
    - Reindexa nós para que o depósito seja o nó 0.
    - Neste código também ignoramos linhas que começam com "..."
      (porque no ambiente de teste as instâncias estavam truncadas),
      mas os seus arquivos oficiais não devem ter isso.
    """
    name = ""
    capacity: Optional[int] = None
    coords_raw: Dict[int, Tuple[float, float]] = {}
    demand_raw: Dict[int, int] = {}
    depot_index_old: Optional[int] = None
    mode: Optional[str] = None

    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for raw in f:
            line = raw.strip()
            if not line:
                continue

            # Cabeçalho
            if ":" in line and mode is None:
                key, val = [x.strip() for x in line.split(":", 1)]
                key = key.upper()
                if key == "NAME":
                    name = val
                elif key == "CAPACITY":
                    try:
                        capacity = int(val.split()[0])
                    except ValueError:
                        pass
                elif key == "NODE_COORD_SECTION":
                    mode = "NODE"
                elif key == "DEMAND_SECTION":
                    mode = "DEMAND"
                elif key == "DEPOT_SECTION":
                    mode = "DEPOT"
                continue

            # Mudança explícita de seção
            up = line.upper()
            if up.startswith("NODE_COORD_SECTION"):
                mode = "NODE"
                continue
            if up.startswith("DEMAND_SECTION"):
                mode = "DEMAND"
                continue
            if up.startswith("DEPOT_SECTION"):
                mode = "DEPOT"
                continue
            if up.startswith("EOF"):
                break

            # Linhas artificiais "..." (caso de arquivo truncado no ambiente)
            if line.startswith("..."):
                continue

            if mode == "NODE":
                parts = line.split()
                if len(parts) < 3:
                    continue
                i = int(parts[0])
                x = float(parts[1])
                y = float(parts[2])
                coords_raw[i] = (x, y)

            elif mode == "DEMAND":
                parts = line.split()
                if len(parts) < 2:
                    continue
                i = int(parts[0])
                d = int(parts[1])
                demand_raw[i] = d

            elif mode == "DEPOT":
                if line == "-1":
                    continue
                try:
                    depot_index_old = int(line.split()[0])
                except ValueError:
                    pass

    if capacity is None:
        raise ValueError("CAPACITY não encontrada em " + path)
    if not coords_raw:
        raise ValueError("NODE_COORD_SECTION vazio ou ausente em " + path)

    if depot_index_old is None:
        depot_index_old = min(coords_raw.keys())

    # Reindexa: depósito (old depot_index_old) vira 0, demais clientes 1..n
    old_indices = sorted(coords_raw.keys())
    idx_map: Dict[int, int] = {}
    idx_map[depot_index_old] = 0
    cur = 1
    for i in old_indices:
        if i == depot_index_old:
            continue
        idx_map[i] = cur
        cur += 1

    n = len(old_indices) - 1
    coords: List[Tuple[float, float]] = [(0.0, 0.0)] * (n + 1)
    demand: List[int] = [0] * (n + 1)

    for old, (x, y) in coords_raw.items():
        new = idx_map[old]
        coords[new] = (x, y)

    for old, d in demand_raw.items():
        if old not in idx_map:
            continue
        new = idx_map[old]
        demand[new] = d

    return CVRPInstance(name=name, capacity=capacity, coords=coords, demand=demand, depot=0)


# ================================================================
#  Heurísticas construtivas
# ================================================================

def savings_heuristic(inst: CVRPInstance) -> Solution:
    """Heurística de Savings (Clarke & Wright)."""
    routes: Dict[int, Route] = {
        i: [inst.depot, i, inst.depot] for i in all_customers(inst)
    }
    route_of: Dict[int, int] = {i: i for i in all_customers(inst)}

    # calcula savings s_ij = c_0i + c_0j - c_ij
    savings: List[Tuple[int, int, int]] = []
    for i in all_customers(inst):
        for j in all_customers(inst):
            if j <= i:
                continue
            s = inst.dist(inst.depot, i) + inst.dist(inst.depot, j) - inst.dist(i, j)
            savings.append((s, i, j))
    savings.sort(reverse=True)

    for s, i, j in savings:
        ri = route_of[i]
        rj = route_of[j]
        if ri == rj:
            continue

        route_i = routes[ri]
        route_j = routes[rj]

        new_route: Optional[Route] = None
        # i no fim de ri e j no começo de rj
        if route_i[-2] == i and route_j[1] == j:
            new_route = route_i[:-1] + route_j[1:]
        # j no fim de rj e i no começo de ri
        elif route_j[-2] == j and route_i[1] == i:
            new_route = route_j[:-1] + route_i[1:]
        else:
            continue

        if route_demand(inst, new_route) > inst.capacity:
            continue

        new_id = min(ri, rj)
        del_id = max(ri, rj)
        routes[new_id] = new_route
        del routes[del_id]

        for c in new_route:
            if c != inst.depot:
                route_of[c] = new_id

    return list(routes.values())


def insertion_heuristic(inst: CVRPInstance) -> Solution:
    """Heurística de inserção sequencial de menor custo."""
    customers = set(all_customers(inst))
    solution: Solution = []

    if not customers:
        return solution

    while customers:
        if not solution:
            # semente: cliente mais distante do depósito
            seed = max(customers, key=lambda i: inst.dist(inst.depot, i))
            solution.append([inst.depot, seed, inst.depot])
            customers.remove(seed)
            continue

        best_delta: Optional[int] = None
        best_choice: Optional[Tuple[int, int, int]] = None  # (route_idx, pos, k)

        for k in customers:
            for r_idx, route in enumerate(solution):
                if route_demand(inst, route) + inst.demand[k] > inst.capacity:
                    continue
                for pos in range(1, len(route)):
                    prev, nxt = route[pos - 1], route[pos]
                    delta = (inst.dist(prev, k)
                             + inst.dist(k, nxt)
                             - inst.dist(prev, nxt))
                    if best_delta is None or delta < best_delta:
                        best_delta = delta
                        best_choice = (r_idx, pos, k)

        # se não achou inserção viável, abre nova rota
        if best_choice is None:
            seed = max(customers, key=lambda i: inst.dist(inst.depot, i))
            solution.append([inst.depot, seed, inst.depot])
            customers.remove(seed)
        else:
            r_idx, pos, k = best_choice
            solution[r_idx].insert(pos, k)
            customers.remove(k)

    return solution


# ---------------- Route-first, cluster-second --------------------

def nearest_neighbor_tour(inst: CVRPInstance) -> Route:
    unvisited = set(all_customers(inst))
    tour = [inst.depot]
    current = inst.depot
    while unvisited:
        nxt = min(unvisited, key=lambda j: inst.dist(current, j))
        unvisited.remove(nxt)
        tour.append(nxt)
        current = nxt
    tour.append(inst.depot)
    return tour


def two_opt_local_search(inst: CVRPInstance, tour: Route) -> Route:
    """2-opt simples sobre o tour gigante."""
    improved = True
    n = len(tour)
    while improved:
        improved = False
        for i in range(1, n - 2):
            for j in range(i + 1, n - 1):
                a, b = tour[i - 1], tour[i]
                c, d = tour[j], tour[j + 1]
                delta = (inst.dist(a, c) + inst.dist(b, d)
                         - inst.dist(a, b) - inst.dist(c, d))
                if delta < 0:
                    tour[i:j + 1] = reversed(tour[i:j + 1])
                    improved = True
    return tour


def split_tour_dp(inst: CVRPInstance, tour: Route) -> Solution:
    """Algoritmo de split dinâmico aplicado a um tour gigante (RFCS)."""
    seq = [v for v in tour if v != inst.depot]
    n = len(seq)
    # prefixos de demanda
    pref = [0] * (n + 1)
    for i in range(n):
        pref[i + 1] = pref[i] + inst.demand[seq[i]]

    def demand_interval(i: int, j: int) -> int:
        return pref[j] - pref[i]

    def route_cost_ij(i: int, j: int) -> int:
        # rota que atende clientes seq[i..j-1]
        cost = inst.dist(inst.depot, seq[i])
        for k in range(i, j - 1):
            cost += inst.dist(seq[k], seq[k + 1])
        cost += inst.dist(seq[j - 1], inst.depot)
        return cost

    INF = 10 ** 18
    dp = [INF] * (n + 1)
    parent = [-1] * (n + 1)
    dp[0] = 0

    for i in range(n):
        if dp[i] >= INF:
            continue
        for j in range(i + 1, n + 1):
            if demand_interval(i, j) > inst.capacity:
                break
            c = route_cost_ij(i, j)
            if dp[i] + c < dp[j]:
                dp[j] = dp[i] + c
                parent[j] = i

    solution: Solution = []
    j = n
    while j > 0:
        i = parent[j]
        if i < 0:
            raise RuntimeError("Split DP falhou – instância possivelmente inviável.")
        route = [inst.depot] + seq[i:j] + [inst.depot]
        solution.append(route)
        j = i

    solution.reverse()
    return solution


def route_first_cluster_second(inst: CVRPInstance) -> Solution:
    tour = nearest_neighbor_tour(inst)
    tour = two_opt_local_search(inst, tour)
    return split_tour_dp(inst, tour)


# ================================================================
#  Utilidades para metaheurística
# ================================================================

def clone_solution(sol: Solution) -> Solution:
    return [r[:] for r in sol]


def normalize_solution(sol: Solution) -> Solution:
    """Remove rotas vazias e garante que comecem/terminem no depósito."""
    cleaned: Solution = []
    for r in sol:
        if len(r) <= 2:
            continue
        if r[0] != 0:
            r = [0] + r
        if r[-1] != 0:
            r = r + [0]
        cleaned.append(r)
    return cleaned


def register_edges(sol: Solution, edge_freq: Dict[Tuple[int, int], int], inst: CVRPInstance) -> None:
    for r in sol:
        for u, v in zip(r[:-1], r[1:]):
            if u == v:
                continue
            e = (min(u, v), max(u, v))
            edge_freq[e] = edge_freq.get(e, 0) + 1


def diversification_shake(
    inst: CVRPInstance,
    base_sol: Solution,
    edge_freq: Dict[Tuple[int, int], int],
    rng: random.Random,
    strength: int = 3,
) -> Solution:
    """Diversificação: corta rotas nas arestas mais frequentes e faz pequenos shakes."""
    sol = clone_solution(base_sol)

    # corta algumas rotas nas arestas mais frequentes
    for _ in range(strength):
        if not sol:
            break
        r_idx = rng.randrange(len(sol))
        r = sol[r_idx]
        if len(r) <= 3:
            continue
        best_pos = None
        best_freq = -1
        for i in range(1, len(r) - 2):
            u, v = r[i], r[i + 1]
            e = (min(u, v), max(u, v))
            f = edge_freq.get(e, 0)
            if f > best_freq:
                best_freq = f
                best_pos = i
        if best_pos is None:
            continue
        left = r[:best_pos + 1] + [inst.depot]
        right = [inst.depot] + r[best_pos + 1:]
        sol.pop(r_idx)
        if len(left) > 2:
            sol.append(left)
        if len(right) > 2:
            sol.append(right)

    # pequenas recolocações aleatórias
    customers = [c for r in sol for c in r if c != inst.depot]
    rng.shuffle(customers)
    for c in customers[:max(1, len(customers) // 4)]:
        src_route = None
        src_pos = None
        for ri, r in enumerate(sol):
            if c in r[1:-1]:
                src_route = ri
                src_pos = r.index(c)
                break
        if src_route is None:
            continue
        node = sol[src_route].pop(src_pos)
        if len(sol[src_route]) <= 2:
            # mantemos a rota em vez de removê-la para simplicidade
            sol[src_route].insert(src_pos, node)
            continue
        dest_route = rng.randrange(len(sol))
        dest_pos = rng.randint(1, len(sol[dest_route]) - 1)
        sol[dest_route].insert(dest_pos, node)
        if route_demand(inst, sol[dest_route]) > inst.capacity:
            sol[dest_route].pop(dest_pos)
            sol[src_route].insert(src_pos, node)

    return normalize_solution(sol)


# ================================================================
#  Busca Tabu (melhorada)
# ================================================================

def tabu_search(
    inst: CVRPInstance,
    initial: Solution,
    time_limit: float = 60.0,
    max_iter: int = 1000,
    tabu_tenure: Tuple[int, int] = (10, 30),
    max_moves_per_iter: int = 200,
    intensification_every: Optional[int] = 100,
    diversification_every: Optional[int] = 300,
    rng_seed: Optional[int] = None,
) -> Solution:
    """Busca Tabu para CVRP com intensificação e diversificação.

    Melhorias em relação à versão anterior:

    - Geração de vizinhança coerente com a aplicação do movimento
      (não há mais desencontro entre 'neighbors' e 'apply_move').
    - Movimentos considerados:
        * recolocação (relocate) de um cliente entre rotas;
        * troca (swap) de dois clientes.
    - Aspiração: permite movimentos tabu que melhoram o melhor
      custo global.
    - Intensificação: reinício periódico a partir da melhor solução.
    - Diversificação: 'shake' usando memória de frequência de arestas.
    """
    rng = random.Random(rng_seed)

    current = normalize_solution(clone_solution(initial))
    best = normalize_solution(clone_solution(initial))
    best_cost = solution_cost(inst, best)

    tabu: Dict[Tuple, int] = {}
    edge_freq: Dict[Tuple[int, int], int] = {}
    register_edges(current, edge_freq, inst)

    start_time = time.time()
    it = 0

    while it < max_iter and (time.time() - start_time) < time_limit:
        it += 1
        current_cost = solution_cost(inst, current)
        best_move_sol: Optional[Solution] = None
        best_move_delta: Optional[int] = None
        best_move_key: Optional[Tuple] = None
        moves_evaluated = 0

        customers = [c for r in current for c in r if c != inst.depot]
        if not customers:
            break
        rng.shuffle(customers)

        def consider(new_sol: Solution, delta: int, key: Tuple):
            nonlocal best_move_sol, best_move_delta, best_move_key, moves_evaluated
            moves_evaluated += 1
            is_tabu = key in tabu and tabu[key] > it
            # aspiração: aceita movimentos tabu se melhoram o melhor global
            if is_tabu and current_cost + delta >= best_cost:
                return
            if (best_move_sol is None) or (delta < best_move_delta):
                best_move_sol = new_sol
                best_move_delta = delta
                best_move_key = key

        # -------------------- 1) Movimentos de recolocação -------------------
        for c in customers:
            r_from = None
            pos_from = None
            for ri, r in enumerate(current):
                if c in r[1:-1]:
                    r_from = ri
                    pos_from = r.index(c)
                    break
            if r_from is None:
                continue

            for r_to in range(len(current)):
                for pos_to in range(1, len(current[r_to])):  # antes do depósito
                    if r_to == r_from and (pos_to == pos_from or pos_to == pos_from + 1):
                        continue
                    new_sol = clone_solution(current)
                    node = new_sol[r_from].pop(pos_from)
                    # mantemos rotas [0,0] se surgirem; índices permanecem estáveis
                    if r_to >= len(new_sol):
                        continue
                    new_sol[r_to].insert(pos_to, node)
                    # checa capacidade apenas em rotas afetadas
                    if route_demand(inst, new_sol[r_to]) > inst.capacity:
                        continue
                    if route_demand(inst, new_sol[r_from]) > inst.capacity:
                        continue
                    new_cost = solution_cost(inst, new_sol)
                    delta = new_cost - current_cost
                    key = ("relocate", c)
                    consider(new_sol, delta, key)
                    if moves_evaluated >= max_moves_per_iter:
                        break
                if moves_evaluated >= max_moves_per_iter:
                    break
            if moves_evaluated >= max_moves_per_iter:
                break

        # -------------------- 2) Movimentos de troca ------------------------
        if moves_evaluated < max_moves_per_iter:
            # gera pares aleatórios de clientes
            for _ in range(max_moves_per_iter - moves_evaluated):
                i, j = rng.sample(customers, 2)
                r_i = pos_i = r_j = pos_j = None
                for ri, r in enumerate(current):
                    if i in r[1:-1]:
                        r_i = ri
                        pos_i = r.index(i)
                    if j in r[1:-1]:
                        r_j = ri
                        pos_j = r.index(j)
                if r_i is None or r_j is None:
                    continue
                new_sol = clone_solution(current)
                new_sol[r_i][pos_i], new_sol[r_j][pos_j] = new_sol[r_j][pos_j], new_sol[r_i][pos_i]
                if route_demand(inst, new_sol[r_i]) > inst.capacity:
                    continue
                if route_demand(inst, new_sol[r_j]) > inst.capacity:
                    continue
                new_cost = solution_cost(inst, new_sol)
                delta = new_cost - current_cost
                key = ("swap", min(i, j), max(i, j))
                consider(new_sol, delta, key)
                if moves_evaluated >= max_moves_per_iter:
                    break

        if best_move_sol is None:
            # não há vizinhos admissíveis
            break

        # aplica melhor movimento da iteração
        current = normalize_solution(best_move_sol)
        current_cost = solution_cost(inst, current)
        register_edges(current, edge_freq, inst)

        # atualiza lista tabu
        if best_move_key is not None:
            tenure = random.randint(*tabu_tenure)
            tabu[best_move_key] = it + tenure

        # atualiza melhor global
        if current_cost < best_cost:
            best_cost = current_cost
            best = normalize_solution(clone_solution(current))

        # intensificação: reinicia da melhor solução conhecida
        if intensification_every and it % intensification_every == 0:
            current = normalize_solution(clone_solution(best))
            tabu.clear()

        # diversificação: aplica 'shake' baseado em frequência de arestas
        if diversification_every and it % diversification_every == 0:
            current = diversification_shake(inst, best, edge_freq, rng)

    return best


# ================================================================
#  Função auxiliar para rodar uma instância
# ================================================================

def solve_instance(path: str, time_limit: float = 60.0, seed: int = 0):
    inst = parse_tsplib_cvrp(path)
    print(f"Instância: {inst.name}, clientes: {inst.n_customers}, capacidade: {inst.capacity}\n")

    # --------- heurísticas construtivas ---------
    print("Heurística de Savings...")
    t0 = time.time()
    sol_sav = savings_heuristic(inst)
    t1 = time.time()
    print(f"  Custo: {solution_cost(inst, sol_sav)}  | rotas: {len(sol_sav)}  | tempo: {t1 - t0:.2f}s\n")

    print("Heurística de Inserção...")
    t0 = time.time()
    sol_ins = insertion_heuristic(inst)
    t1 = time.time()
    print(f"  Custo: {solution_cost(inst, sol_ins)}  | rotas: {len(sol_ins)}  | tempo: {t1 - t0:.2f}s\n")

    print("Route-first, cluster-second...")
    t0 = time.time()
    sol_rfcs = route_first_cluster_second(inst)
    t1 = time.time()
    print(f"  Custo: {solution_cost(inst, sol_rfcs)}  | rotas: {len(sol_rfcs)}  | tempo: {t1 - t0:.2f}s\n")

    # escolhe a melhor solução construtiva como inicial da Busca Tabu
    candidates = [
        ("savings", sol_sav),
        ("insertion", sol_ins),
        ("rfcs", sol_rfcs),
    ]
    init_name, init_sol = min(candidates, key=lambda kv: solution_cost(inst, kv[1]))
    print(f"Solução inicial usada na Busca Tabu: {init_name}\n")

    # --------- Busca Tabu ---------
    print("Busca Tabu (com intensificação + diversificação)...")
    t0 = time.time()
    best = tabu_search(inst, init_sol, time_limit=time_limit, rng_seed=seed)
    t1 = time.time()
    print(f"  Custo: {solution_cost(inst, best)}  | rotas: {len(best)}  | tempo: {t1 - t0:.2f}s\n")

    return {
        "instance": inst.name,
        "n_customers": inst.n_customers,
        "capacity": inst.capacity,
        "savings_cost": solution_cost(inst, sol_sav),
        "savings_routes": len(sol_sav),
        "insertion_cost": solution_cost(inst, sol_ins),
        "insertion_routes": len(sol_ins),
        "rfcs_cost": solution_cost(inst, sol_rfcs),
        "rfcs_routes": len(sol_rfcs),
        "tabu_cost": solution_cost(inst, best),
        "tabu_routes": len(best),
        "tabu_time": t1 - t0,
    }


if __name__ == "__main__":
    TIME_LIMIT = 60.0 * 30
    SEED = 0

    paths = [
        "instance1.vrp",
        "instance2.vrp",
        "instance3.vrp",
        "instance4.vrp",
        "instance5.vrp",
        "instance6.vrp",
        "instance7.vrp",
        "instance8.vrp",
    ]

    base = "."
    all_results = []

    for p in paths:
        full = f"{base}/{p}"
        try:
            res = solve_instance(full, time_limit=TIME_LIMIT, seed=SEED)
            all_results.append(res)
        except Exception as e:
            print(f"Falha ao resolver {p}: {e}")
            print("-" * 40)

    # === A PARTIR DAQUI: CRIA PASTA E SALVA LÁ ===
    if all_results:
        # 1) criar pasta resultados (se não existir)
        OUTPUT_DIR = "resultados"
        os.makedirs(OUTPUT_DIR, exist_ok=True)

        import pandas as pd
        import matplotlib.pyplot as plt

        df = pd.DataFrame(all_results)

        # caminhos dos arquivos dentro da pasta
        csv_path   = os.path.join(OUTPUT_DIR, "resultados_cvrp.csv")
        xlsx_path  = os.path.join(OUTPUT_DIR, "resultados_cvrp.xlsx")
        tex_path   = os.path.join(OUTPUT_DIR, "tabela_resultados.tex")
        png_custo  = os.path.join(OUTPUT_DIR, "custos_por_instancia.png")
        png_rotas  = os.path.join(OUTPUT_DIR, "veiculos_por_instancia.png")
        png_tempo  = os.path.join(OUTPUT_DIR, "tempo_tabu_por_instancia.png")

        # 2) salvar CSV e Excel
        df.to_csv(csv_path, index=False)
        df.to_excel(xlsx_path, index=False)
        print(f"\nArquivos '{csv_path}' e '{xlsx_path}' gerados.")

        # 3) tabela LaTeX
        cols_tabela = [
            "instance",
            "savings_cost", "savings_routes",
            "insertion_cost", "insertion_routes",
            "rfcs_cost", "rfcs_routes",
            "tabu_cost", "tabu_routes",
        ]
        df_tab = df[cols_tabela]
        latex_table = df_tab.to_latex(index=False, float_format="%.0f")

        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(latex_table)
        print(f"Arquivo '{tex_path}' gerado.")

        # 4) gráficos
        x = df["instance"]

        # custos
        plt.figure()
        plt.plot(x, df["savings_cost"], marker="o", label="Savings")
        plt.plot(x, df["insertion_cost"], marker="o", label="Inserção")
        plt.plot(x, df["rfcs_cost"], marker="o", label="RFCS")
        plt.plot(x, df["tabu_cost"], marker="o", label="Tabu")
        plt.xlabel("Instância")
        plt.ylabel("Custo total")
        plt.title("Custo por instância e método")
        plt.xticks(rotation=45)
        plt.legend()
        plt.tight_layout()
        plt.savefig(png_custo, dpi=300)
        plt.close()

        # número de veículos
        plt.figure()
        plt.plot(x, df["savings_routes"], marker="o", label="Savings")
        plt.plot(x, df["insertion_routes"], marker="o", label="Inserção")
        plt.plot(x, df["rfcs_routes"], marker="o", label="RFCS")
        plt.plot(x, df["tabu_routes"], marker="o", label="Tabu")
        plt.xlabel("Instância")
        plt.ylabel("Número de veículos (rotas)")
        plt.title("Número de veículos por instância e método")
        plt.xticks(rotation=45)
        plt.legend()
        plt.tight_layout()
        plt.savefig(png_rotas, dpi=300)
        plt.close()

        # tempo da tabu
        plt.figure()
        plt.bar(x, df["tabu_time"])
        plt.xlabel("Instância")
        plt.ylabel("Tempo (s)")
        plt.title("Tempo da Busca Tabu por instância")
        plt.xticks(rotation=45)
        plt.tight_layout()
        plt.savefig(png_tempo, dpi=300)
        plt.close()

        print(f"Gráficos salvos em:\n - {png_custo}\n - {png_rotas}\n - {png_tempo}")
    else:
        print("Nenhum resultado para salvar.")

