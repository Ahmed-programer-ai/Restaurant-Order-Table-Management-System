class PriorityQueue:
    """Min-heap ordered by (priority, arrival sequence)."""

    def __init__(self):
        self._heap = []

    def push(self, priority, sequence, value):
        item = (priority, sequence, value)
        self._heap.append(item)
        index = len(self._heap) - 1
        while index > 0:
            parent = (index - 1) // 2
            if self._heap[parent] <= item:
                break
            self._heap[index] = self._heap[parent]
            index = parent
        self._heap[index] = item

    def peek(self):
        return self._heap[0][2] if self._heap else None

    def pop(self):
        if not self._heap:
            return None
        root = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            index = 0
            size = len(self._heap)
            while True:
                left = index * 2 + 1
                right = left + 1
                if left >= size:
                    break
                child = right if right < size and self._heap[right] < self._heap[left] else left
                if self._heap[child] >= last:
                    break
                self._heap[index] = self._heap[child]
                index = child
            self._heap[index] = last
        return root[2]

    def to_list(self):
        return [item[2] for item in sorted(self._heap)]

    def __len__(self):
        return len(self._heap)
