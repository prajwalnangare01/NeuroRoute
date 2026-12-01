"""Capability, deprecation, and modality compatibility checks against the verified Model Catalogue."""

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
    """Verify active status, input modality flags, and required capabilities deterministically."""
    if model.status == "deprecated":
        rep = f" Replaced by {model.replacement_model_id}." if model.replacement_model_id else ""
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=[],
            missing_capabilities=list(query_analysis.required_capabilities),
            reason=f"{model.display_name} is marked deprecated.{rep}",
        )

    if not model.is_enabled:
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=[],
            missing_capabilities=list(query_analysis.required_capabilities),
            reason=f"{model.display_name} is disabled in the catalogue.",
        )

    req_modality = query_analysis.input_modality.strip().lower()
    supported_modalities = {m.strip().lower() for m in model.supported_modalities}
    modality_ok = (not req_modality) or (req_modality in supported_modalities)
    if req_modality == "image" and not model.compatibility.supports_image_in:
        modality_ok = False
    elif req_modality == "audio" and not model.compatibility.supports_audio_in:
        modality_ok = False
    elif req_modality == "video" and not model.compatibility.supports_video_in:
        modality_ok = False

    if not modality_ok:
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

    if "multimodal_image" in missing and not model.compatibility.supports_image_in:
        return CompatibilityAssessment(
            is_compatible=False,
            matched_capabilities=matched,
            missing_capabilities=missing,
            reason=f"{model.display_name} lacks verified image input compatibility.",
        )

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
        reason=f"All {len(matched)} required capabilities and modality '{req_modality}' verified.",
    )
