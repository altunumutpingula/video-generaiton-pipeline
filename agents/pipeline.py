"""
Pipeline Orchestration for ADK Pipeline.

Combines all agents using SequentialAgent and LoopAgent patterns.
"""

from google.adk.agents import LlmAgent, SequentialAgent

from agents.analyzer import analyzer_agent
from agents.planner import planner_agent
from agents.coder import coder_agent
from agents.reviewer import reviewer_agent


# ============================================================================
# CODE REVIEW PIPELINE (Generator-Critic Pattern)
# ============================================================================

code_review_pipeline = SequentialAgent(
    name="CodeReviewPipeline",
    description="Kod uretir ve inceler (Generator-Critic pattern)",
    sub_agents=[coder_agent, reviewer_agent]
)


# ============================================================================
# STEP PROCESSOR (handles single step)
# ============================================================================

step_processor = SequentialAgent(
    name="StepProcessor",
    description="Tek bir adimi isler: kod uret → incele",
    sub_agents=[code_review_pipeline]
)


# ============================================================================
# EXECUTOR AGENT
# ============================================================================

EXECUTOR_INSTRUCTION = """Sen bir video uretim yoneticisin.

Verilen Manim kodunu render et ve Turkce seslendirme ekle.

## GOREVLER

1. Kodu validate et
2. render_manim_code tool'unu cagir
3. Basariliysa generate_turkish_audio tool'unu cagir
4. add_audio_to_video tool'unu cagir
5. Sonucu raporla

## HATA DURUMUNDA
Render basarisiz olursa:
- Hata mesajini analiz et
- Coder agente geri bildirim ver
- Tekrar dene (max 3 deneme)
"""

executor_agent = LlmAgent(
    name="Executor",
    model="gemini-3-pro-preview",
    description="Kodu render eder ve seslendirme ekler",
    instruction=EXECUTOR_INSTRUCTION,
    output_key="step_video"
    # Tools will be added in main.py when runner is configured
)


# ============================================================================
# COMBINER AGENT
# ============================================================================

COMBINER_INSTRUCTION = """Sen bir video editorisin.

Tum adim videolarini birlestir ve final video olustur.

## GOREVLER
1. Tum step_video dosyalarini topla
2. combine_videos tool'unu cagir
3. Final video yolunu raporla
"""

combiner_agent = LlmAgent(
    name="Combiner",
    model="gemini-3-pro-preview",
    description="Tum adim videolarini birlestirir",
    instruction=COMBINER_INSTRUCTION,
    output_key="final_video"
)


# ============================================================================
# MAIN PIPELINE
# ============================================================================

# Phase 1: Analysis and Planning
analysis_pipeline = SequentialAgent(
    name="AnalysisPipeline",
    description="Goruntu analizi ve animasyon planlamasi",
    sub_agents=[analyzer_agent, planner_agent]
)

# Full pipeline (simplified - step iteration handled in main.py)
main_pipeline = SequentialAgent(
    name="MathVideoGenerator",
    description="Matematik soru goruntusunden video uretir",
    sub_agents=[
        analyzer_agent,      # Image → question_data
        planner_agent,       # question_data → animation_plan
    ]
)


# ============================================================================
# PIPELINE FACTORY
# ============================================================================

def create_full_pipeline(with_tools: bool = False):
    """
    Create the full video generation pipeline.

    Args:
        with_tools: Whether to include tool configurations

    Returns:
        Configured SequentialAgent pipeline
    """
    return SequentialAgent(
        name="FullMathVideoGenerator",
        description="Matematik sorusu goruntusunden tam video uretim pipeline'i",
        sub_agents=[
            analyzer_agent,
            planner_agent,
            # Note: Step iteration is handled in main.py runner loop
            # because ADK doesn't have native for-each-step support
        ]
    )
