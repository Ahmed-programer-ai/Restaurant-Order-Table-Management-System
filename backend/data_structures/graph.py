from collections import deque


class TableGraph:
    def __init__(self):
        self.adjacency = {}

    def add_vertex(self, vertex):
        self.adjacency.setdefault(vertex, [])

    def add_edge(self, first, second):
        self.add_vertex(first)
        self.add_vertex(second)
        if second not in self.adjacency[first]:
            self.adjacency[first].append(second)
        if first not in self.adjacency[second]:
            self.adjacency[second].append(first)

    def _traverse(self, start, breadth_first):
        if start not in self.adjacency:
            return None
        visited = set()
        order = []
        pending = deque([start])
        visited.add(start)
        while pending:
            current = pending.popleft() if breadth_first else pending.pop()
            order.append(current)
            neighbors = self.adjacency[current]
            for neighbor in (neighbors if breadth_first else reversed(neighbors)):
                if neighbor not in visited:
                    visited.add(neighbor)
                    pending.append(neighbor)
        return order

    def bfs(self, start):
        return self._traverse(start, True)

    def dfs(self, start):
        return self._traverse(start, False)

    def path(self, start, end):
        if start not in self.adjacency or end not in self.adjacency:
            return None
        parents = {start: None}
        pending = deque([start])
        while pending:
            current = pending.popleft()
            if current == end:
                route = []
                while current is not None:
                    route.append(current)
                    current = parents[current]
                return list(reversed(route))
            for neighbor in self.adjacency[current]:
                if neighbor not in parents:
                    parents[neighbor] = current
                    pending.append(neighbor)
        return None
