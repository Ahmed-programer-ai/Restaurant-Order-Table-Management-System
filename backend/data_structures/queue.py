class _QueueNode:
    def __init__(self, value):
        self.value = value
        self.next = None


class Queue:
    def __init__(self):
        self.front = None
        self.rear = None
        self.length = 0

    def enqueue(self, value):
        node = _QueueNode(value)
        if self.rear is None:
            self.front = self.rear = node
        else:
            self.rear.next = node
            self.rear = node
        self.length += 1

    def dequeue(self):
        if self.front is None:
            return None
        value = self.front.value
        self.front = self.front.next
        if self.front is None:
            self.rear = None
        self.length -= 1
        return value

    def remove(self, predicate):
        previous = None
        current = self.front
        while current is not None:
            if predicate(current.value):
                if previous is None:
                    self.front = current.next
                else:
                    previous.next = current.next
                if self.rear is current:
                    self.rear = previous
                self.length -= 1
                return current.value
            previous, current = current, current.next
        return None

    def to_list(self):
        values = []
        current = self.front
        while current is not None:
            values.append(current.value)
            current = current.next
        return values

    def __len__(self):
        return self.length
