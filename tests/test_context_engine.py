import unittest
from brain.context_engine import ContextEngine, ContextItem


class TestContextEngine(unittest.TestCase):
    def setUp(self):
        self.engine=ContextEngine()
    def test_relevance_ranking(self):
        items=[ContextItem("a","basketball training",priority=0),
               ContextItem("b","Alontito cognitive architecture",priority=0)]
        result=self.engine.select("Alontito architecture",items,token_budget=100)
        self.assertEqual(result[0].item.item_id,"b")
    def test_budget_bound(self):
        items=[ContextItem("a","x"*100),ContextItem("b","short")]
        result=self.engine.select("query",items,token_budget=3)
        self.assertLessEqual(sum(x.estimated_tokens for x in result),3)
    def test_duplicate_ids(self):
        items=[ContextItem("a","first"),ContextItem("a","second")]
        result=self.engine.select("query",items,token_budget=10)
        self.assertEqual(len(result),1)
    def test_provenance(self):
        result=self.engine.build("query",[ContextItem("a","note",source_ref="source")],token_budget=10)
        self.assertEqual(result["items"][0]["source_ref"],"source")
    def test_zero_item_limit(self):\n        self.assertEqual(self.engine.select("q",[ContextItem("a","text")],token_budget=10,max_items=0),[])\n    def test_validation(self):
        with self.assertRaises(ValueError): self.engine.select("",[],token_budget=1)
        with self.assertRaises(ValueError): self.engine.select("q",[],token_budget=-1)


if __name__=="__main__": unittest.main()
