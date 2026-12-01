"""Capability and modality compatibility checks against the Model Catalogue."""

from dataclasses import dataclass
from typing import List

from app.gemini_service.schemas import QueryAnalysisResult
from app.model_registry.schemas import ModelCatalogueOut


@dataclass
class CompatibilityAssessment:
    """Result of checking whether a catalogue model satisfies query requirements."""

    is_compatible: bool
    matched_capabilities: List[str]
    missing_capabilities: List[str]
    reason: str


def check_model_compatibility(
    model: ModelCatalogueOut,
    query_analysis: QueryAnalysisResult,
) -> CompatibilityAssessment:
    """Verify input modality and required capabilities deterministically."""
    if not model.is_enabled:
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=[],
            missing_capabilities=list(query_analysis.required_capabilities),
            reason=f"{model.display_name} is disabled in the catalogue.",
        )

    req_modality = query_analysis.input_modality.strip().lower()
    supported_modalities = {m.strip().lower() for m in model.supported_modalities}
    if req_modality and req_modality not in supported_modalities:
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=[],
            missing_capabilities=list(query_analysis.required_capabilities),
            reason=(
                f"Requires '{req_modality}' input modality, which {model.display_name} "
                f"does not support ({sorted(supported_modalities)})."
            ),
        )

    model_caps = {c.strip().lower() for c in model.capabilities}
    required_caps = [c.strip().lower() for c in query_analysis.required_capabilities]

    matched = [c for c in required_caps if c in model_caps]
    missing = [c for c in required_caps if c not in model_caps]

    # Multimodal image capability check if listed in required_capabilities
    if "multimodal_image" in missing:
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=matched,
            missing_capabilities=missing,
            reason=f"{model.display_name} lacks required 'multimodal_image' capability.",
        )

    # Require at least one matching capability (or all if only 1 capability required)
    if required_caps and not matched:
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=matched,
            missing_capabilities=missing,
            reason=f"{model.display_name} supports none of the required capabilities: {missing}.",
        )

    if missing:
        return CompatibilityAssessment(
            is_compatible=True,
            matched_capabilities=matched,
            missing_capabilities=missing,
            reason=f"Partial capability match ({len(matched)}/{len(required_caps)}); missing: {missing}.",
        )

    return CompatibilityAssessment(
        is_compatible=True,
        matched_capabilities=matched,
        missing_capabilities=[],
        reason=f"All {len(matched)} required capabilities and modality '{req_modality}' supported.",
    )
