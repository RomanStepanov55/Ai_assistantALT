"""Deterministic bounded context selection foundation for ACA 2.0."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Iterable


@dataclass(frozen=True)
class ContextItem:
    item_id: str
    text: str
    kind: str = "memory"
    tags: tuple = ()
    source_ref: str = ""
    priority: float = 0.0
    recency: float = 0.0

    def __post_init__(self):
        if not isinstance(self.item_id,str) or not self.item_id.strip():
            raise ValueError("item_id must be non-empty")
        if not isinstance(self.text,str) or not self.text.strip():
            raise ValueError("text must be non-empty")
        if isinstance(self.priority,bool) or not isinstance(self.priority,(int,float)):
            raise ValueError("priority must be numeric")
        if isinstance(self.recency,bool) or not isinstance(self.recency,(int,float)):
            raise ValueError("recency must be numeric")


@dataclass(frozen=True)
class SelectedContext:
    item: ContextItem
    score: float
    estimated_tokens: int


class ContextEngine:
    """Token-budgeted selection with deterministic ranking and provenance retention.

    Token estimation is intentionally approximate (characters/4), not tokenizer-specific.
    """
    def estimate_tokens(self, text: str) -> int:
        return max(1, (len(text)+3)//4)

    @staticmethod
    def _terms(text: str):
        return {t.casefold() for t in text.split() if len(t)>2}

    def score(self, query: str, item: ContextItem) -> float:
        q=self._terms(query)
        t=self._terms(item.text+" "+" ".join(item.tags)+" "+item.kind)
        overlap=len(q&t)
        coverage=overlap/max(1,len(q))
        return coverage*4.0 + item.priority + max(0.0,min(1.0,item.recency))*0.25

    def select(self, query: str, items: Iterable[ContextItem], *,
               token_budget: int, max_items: int=20) -> list:
        if not isinstance(query,str) or not query.strip():
            raise ValueError("query must be non-empty")
        if isinstance(token_budget,bool) or not isinstance(token_budget,int) or token_budget<0:
            raise ValueError("token_budget must be a non-negative integer")
        if isinstance(max_items,bool) or not isinstance(max_items,int) or max_items<0:
            raise ValueError("max_items must be a non-negative integer")
        if max_items == 0:
            return []
        unique={}
        for item in items:
            if not isinstance(item,ContextItem):
                raise TypeError("items must be ContextItem instances")
            if item.item_id not in unique:
                unique[item.item_id]=item
        ranked=sorted(unique.values(),key=lambda i:(-self.score(query,i),i.item_id))
        result=[]; used=0
        for item in ranked:
            estimate=self.estimate_tokens(item.text)
            if estimate>token_budget-used:
                continue
            result.append(SelectedContext(item,self.score(query,item),estimate))
            used+=estimate
            if len(result)>=max_items: break
        return result

    def build(self, query: str, items: Iterable[ContextItem], *,
              token_budget: int, max_items: int=20) -> dict:
        selected=self.select(query,items,token_budget=token_budget,max_items=max_items)
        return {"query":query,"items":[{"item_id":x.item.item_id,"text":x.item.text,
                "kind":x.item.kind,"source_ref":x.item.source_ref,"score":x.score,
                "estimated_tokens":x.estimated_tokens} for x in selected],
                "estimated_tokens":sum(x.estimated_tokens for x in selected),
                "token_budget":token_budget}
