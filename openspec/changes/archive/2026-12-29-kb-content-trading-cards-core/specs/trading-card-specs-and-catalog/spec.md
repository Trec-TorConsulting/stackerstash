# Spec Delta

## MODIFIED Requirements

### Requirement: Official trading card grading centering and subgrade rubrics
The system SHALL store static grading centering tolerances and subgrade rubrics for PSA, BGS (including Black Label 10), CGC, SGC, and TAG (1000-point scale) to ground raw card grade estimation and grading ROI analysis.

#### Scenario: Ground raw card grade estimate with official centering rubric
- **WHEN** a user views `EstimatedGradeCard` or runs grading ROI analysis for a raw `CARD` item
- **THEN** the system surfaces the target service's centering threshold (such as PSA 10 approximately `55/45` front and `75/25` back, or BGS Pristine `50/50` front) alongside fee-backed `grading_upside_usd`
