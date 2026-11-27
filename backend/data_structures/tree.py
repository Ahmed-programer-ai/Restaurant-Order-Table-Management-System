class TreeNode:
    def __init__(self, value):
        self.value = value
        self.children = []


class CategoryTree:
    def __init__(self):
        self.roots = []
        self._nodes = {}

    def add(self, category_id, name, parent_id=None):
        if category_id in self._nodes:
            raise ValueError("Category already exists")
        node = TreeNode({"id": category_id, "name": name, "parent_id": parent_id})
        if parent_id is None:
            self.roots.append(node)
        else:
            parent = self._nodes.get(parent_id)
            if parent is None:
                raise ValueError("Parent category does not exist")
            parent.children.append(node)
        self._nodes[category_id] = node
        return node

    def find(self, category_id):
        node = self._nodes.get(category_id)
        return node.value if node else None

    def preorder(self):
        result = []

        def visit(node):
            result.append(dict(node.value, children=[child.value["id"] for child in node.children]))
            for child in node.children:
                visit(child)

        for root in self.roots:
            visit(root)
        return result
