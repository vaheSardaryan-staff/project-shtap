"""Read-only knowledge base (public for transparency: every decision can be traced)."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_services
from app.container import Services

router = APIRouter(tags=["knowledge base"])


@router.get("/ontology/concepts", summary="SNOMED CT concepts known to the classifier")
async def list_concepts(lang: str = "en", svc: Services = Depends(get_services)) -> List[Dict[str, Any]]:
    weights = svc.kb.rules.concept_weights
    onto = svc.kb.ontology
    return [
        {"sctid": c.sctid, "key": c.key, "fsn": c.fsn, "semantic_tag": c.semantic_tag,
         "body_system": c.body_system, "term": c.term(lang), "terms": c.terms,
         "acuity_weight": weights[c.key],
         "is_a": [{"sctid": s, "term": t} for s, t in onto.parents(c.key)] if onto.hierarchy else []}
        for c in onto.concepts
    ]


@router.get("/ontology/concepts/{ref}")
async def get_concept(ref: str, svc: Services = Depends(get_services)) -> Dict[str, Any]:
    concept = svc.kb.ontology.find(ref)
    if concept is None:
        raise HTTPException(404, "concept not found")
    matchers = [m.description for m in svc.kb.lexicon.matchers if m.concept_key == concept.key]
    rules = [r.id for r in svc.kb.rules.rules if concept.key in r.when.referenced_concepts()]
    onto = svc.kb.ontology
    hierarchy: Dict[str, Any] = {}
    if onto.hierarchy:
        hierarchy = {
            "edition": onto.hierarchy.edition,
            "is_a": [{"sctid": s, "term": t} for s, t in onto.parents(concept.key)],
            "ancestors": [{"sctid": s, "term": onto.name(s)} for s in onto.ancestors(concept.key)],
        }
    return {"sctid": concept.sctid, "key": concept.key, "fsn": concept.fsn,
            "body_system": concept.body_system, "terms": concept.terms,
            "acuity_weight": svc.kb.rules.concept_weights[concept.key],
            "lexicon_matchers": matchers, "referenced_by_rules": rules, **hierarchy}


@router.get("/rules", summary="Inference rule tables (transparency)")
async def list_rules(svc: Services = Depends(get_services)) -> Dict[str, Any]:
    rb = svc.kb.rules
    return {
        "version": rb.version,
        "levels": [vars(lv) for lv in rb.levels],
        "modifier_adjustments": rb.modifier_adjustments,
        "rules": [{"id": r.id, "title": r.title, "category": r.category,
                   "add": r.then.add, "floor": r.then.floor, "flags": list(r.then.flags),
                   "concepts": r.when.referenced_concepts(), "snomed_constraints": list(r.when.constraints),
                   "rationale": r.rationale}
                  for r in rb.rules],
    }
