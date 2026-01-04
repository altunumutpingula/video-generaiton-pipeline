"""
Math Video Generator - Main Entry Point

Generates step-by-step educational videos from math question images.
Uses Google ADK with multi-agent pipeline.

Usage:
    python main.py <image_path>

Example:
    python main.py example_questions/image\ copy\ 7.png
"""

import os
import sys
import json
import base64
import time
import logging
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from datetime import datetime

from dotenv import load_dotenv

load_dotenv()

from google import genai
from google.genai import types

from tools.manim_tools import validate_manim_code, render_manim_code, auto_fix_manim_code
from tools.tts_tools import generate_turkish_audio, concatenate_audio_files
from tools.video_tools import combine_videos, add_audio_to_video


# ============================================================================
# LOGGING SETUP
# ============================================================================

class ColoredFormatter(logging.Formatter):
    """Custom formatter with colors for terminal output."""

    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
        'RESET': '\033[0m',
        'BOLD': '\033[1m',
        'DIM': '\033[2m',
    }

    def format(self, record):
        color = self.COLORS.get(record.levelname, self.COLORS['RESET'])
        reset = self.COLORS['RESET']
        dim = self.COLORS['DIM']

        # Format timestamp
        timestamp = datetime.fromtimestamp(record.created).strftime('%H:%M:%S.%f')[:-3]

        # Format message
        formatted = f"{dim}[{timestamp}]{reset} {color}{record.levelname:8}{reset} {record.getMessage()}"
        return formatted


def setup_logging(verbose: bool = True):
    """Configure logging for the pipeline."""
    logger = logging.getLogger('pipeline')
    logger.setLevel(logging.DEBUG if verbose else logging.INFO)

    # Console handler
    console = logging.StreamHandler()
    console.setFormatter(ColoredFormatter())
    logger.addHandler(console)

    # File handler
    log_file = Path("video_output") / "pipeline.log"
    log_file.parent.mkdir(exist_ok=True)
    file_handler = logging.FileHandler(log_file, mode='w')
    file_handler.setFormatter(logging.Formatter(
        '%(asctime)s | %(levelname)8s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    ))
    logger.addHandler(file_handler)

    return logger


# Global logger
log = setup_logging()


# ============================================================================
# TIMING UTILITIES
# ============================================================================

class Timer:
    """Context manager for timing operations."""

    def __init__(self, name: str):
        self.name = name
        self.start_time = None
        self.end_time = None

    def __enter__(self):
        self.start_time = time.time()
        log.debug(f"⏱️  Starting: {self.name}")
        return self

    def __exit__(self, *args):
        self.end_time = time.time()
        duration = self.end_time - self.start_time
        log.info(f"⏱️  {self.name}: {duration:.2f}s")

    @property
    def duration(self):
        if self.start_time and self.end_time:
            return self.end_time - self.start_time
        return 0


@dataclass
class PipelineStats:
    """Track pipeline statistics."""
    start_time: float = field(default_factory=time.time)
    api_calls: int = 0
    api_time: float = 0
    render_attempts: int = 0
    render_successes: int = 0
    steps_completed: int = 0
    steps_failed: int = 0

    def log_summary(self):
        total_time = time.time() - self.start_time
        log.info("=" * 60)
        log.info("📊 PIPELINE ISTATISTIKLERI")
        log.info("=" * 60)
        log.info(f"   Toplam sure: {total_time:.1f}s")
        log.info(f"   API cagrilari: {self.api_calls} ({self.api_time:.1f}s)")
        log.info(f"   Render denemeleri: {self.render_attempts}")
        log.info(f"   Basarili renderlar: {self.render_successes}")
        log.info(f"   Tamamlanan adimlar: {self.steps_completed}")
        log.info(f"   Basarisiz adimlar: {self.steps_failed}")
        if self.api_calls > 0:
            log.info(f"   Ort. API suresi: {self.api_time/self.api_calls:.2f}s")
        log.info("=" * 60)


# ============================================================================
# CONFIGURATION
# ============================================================================

@dataclass
class Config:
    """Pipeline configuration."""
    model: str = "gemini-3-pro-preview"  # Better model for quality
    output_dir: str = "video_output"
    max_code_retries: int = 5
    video_quality: str = "low"  # low, medium, high
    tts_voice: str = "Orus"
    verbose: bool = True


# ============================================================================
# PROMPTS - SINGLE SCENE APPROACH
# ============================================================================

ANALYZER_PROMPT = """Sen bir matematik soru analiz uzmanısin.

Bu goruntudeki matematik sorusunu analiz et:

1. Soru metnini tam olarak yaz
2. Sekli detayli tanimla (tur, noktalar, kenarlar, acilar)
3. Verilen degerleri listele
4. Sorulan degeri belirt
5. Cozum adimlarini sirayla yaz (Turkce)

Matematiksel sembolleri Unicode olarak yaz: √, ², ³, ⊥, ∠, π
"""

PLANNER_PROMPT = """Sen bir matematik animasyon planlayicisin.

Bu soru icin TEK BIR SAHNE icinde tum cozumu gosteren animasyon plani olustur:

{question_data}

ONEMLI:
- Tum animasyonlar TEK SAHNE icinde sirayla gosterilecek
- Her faz onceki fazlarin USTUNE eklenecek - hicbir sey silinmeyecek
- Her fazin AYRI bir narration_tr metni olmali (ogretmen gibi anlat)

KURALLAR:
1. TEK Manim Scene icinde tum cozum
2. Her faz onceki elemanlari KORUYARAK yeni elemanlar ekler
3. SADECE: Polygon, Triangle, Circle, Line, Arrow, DashedLine, Dot, Arc, Text, VGroup
4. SADECE: Create, Write, FadeIn, FadeOut, Indicate, Circumscribe
5. MathTex KULLANMA - Text() ile Unicode kullan (√, ², ⊥, ∠)
6. Koordinatlar: X: -7 ile 7, Y: -4 ile 4
7. Sekil SOL tarafta, hesaplamalar SAG tarafta
8. Her faz icin DETAYLI narration_tr yaz (animasyonla senkron olacak)

JSON formati:
{{
    "problem_summary_tr": "...",
    "solution_approach_tr": "...",
    "final_answer": "...",
    "geometry": {{
        "type": "triangle/circle/etc",
        "vertices": {{"A": [x, y, 0], "B": [x, y, 0], ...}},
        "special_points": {{"D": [x, y, 0], ...}},
        "labels_positions": {{"A": [x, y, 0], ...}}
    }},
    "animation_sequence": [
        {{
            "phase": 1,
            "title_tr": "Sekli Ciz",
            "description_tr": "ABC ucgenini ve AD yuksekligini ciz",
            "actions": ["Create(triangle)", "Write(labels)", "Create(height_line)"],
            "narration_tr": "Simdi ABC dik ucgenimizi cizelim. A noktasi tepede, B ve C noktalari tabanda yer aliyor. A noktasindan BC kenarına indirilen dikme AD'yi de ciziyoruz."
        }},
        {{
            "phase": 2,
            "title_tr": "Verileri Yaz",
            "description_tr": "Verilen degerleri sekil uzerine yaz",
            "actions": ["Write(BD=4)", "Write(DC=6)", "Create(angle_arc)"],
            "narration_tr": "Soruda bize BD uzunlugu 4 birim, DC uzunlugu 6 birim olarak verilmis. Ayrica C acisini x olarak adlandiriyoruz."
        }},
        {{
            "phase": 3,
            "title_tr": "Hesaplama",
            "description_tr": "Formul uygula",
            "actions": ["Write(formula)", "Write(result)"],
            "narration_tr": "Oklid bagintisini uygulayalim. Yuksekligin karesi, hipotenusun iki parcasinin carpimidir. AD kare esittir 4 carpi 6, yani 24. Dolayisiyla AD esittir 2 kok 6."
        }}
    ]
}}

ONEMLI: Her fazin narration_tr'si 2-4 cumle olmali ve o fazdaki animasyonlari ANLATMALI.
"""

CODER_PROMPT = """Sen Manim Community v0.19 kod uzmanısin.

Asagidaki plana gore TEK BIR SAHNE icinde tum matematik cozumunu gosteren Manim kodu yaz:

{plan}

KRITIK KURALLAR:
1. SINIF ADI: class MathSolution(Scene)
2. TEK SAHNE - tum animasyonlar construct() icinde sirayla
3. GEOMETRI SOL TARAFTA (x: -5 ile 0), HESAPLAMALAR SAG TARAFTA (x: 1 ile 6)
4. Her yeni eleman ONCEKI elemanlarin USTUNE eklenir - hicbir sey silinmez
5. Text() kullan, MathTex/Tex ASLA KULLANMA
6. [x, y, 0] kullan, np.array KULLANMA
7. numpy import ETME
8. Unicode matematik sembolleri: √ ² ³ ⁴ ⁵ ⁶ ⁷ ⁸ ⁹ ⁰ ₀ ₁ ₂ ₃ ₄ ₅ ₆ ⊥ ∠ π ≈ ≠ ≤ ≥ × ÷ ±
9. Turkce karakterler: ö ü ş ğ ı ç
10. Her onemli adimdan sonra self.wait(1) ekle
11. Sonunda self.wait(3) ekle

IZINLI SINIFLAR:
- Shapes: Polygon, Triangle, Circle, Rectangle, Square, Line, Arrow, DashedLine, Dot, Arc, Angle, RightAngle
- Text: Text (SADECE BU - MathTex YASAK)
- Groups: VGroup, Group
- Animations: Create, Write, FadeIn, FadeOut, Indicate, Circumscribe, GrowFromCenter

ORNEK YAPI:
```python
from manim import *

class MathSolution(Scene):
    def construct(self):
        # 1. GEOMETRI (sol taraf)
        A, B, C = [-4, 2, 0], [-5, -1, 0], [-2, -1, 0]
        triangle = Polygon(A, B, C, color=WHITE)

        label_a = Text("A", font_size=24).next_to(A, UP)
        labels = VGroup(label_a, ...)

        self.play(Create(triangle))
        self.play(Write(labels))
        self.wait(1)

        # 2. VERILER (sekil uzerine)
        value_bd = Text("4", font_size=20).move_to(...)
        self.play(Write(value_bd))
        self.wait(1)

        # 3. HESAPLAMALAR (sag taraf)
        step1 = Text("AD² = BD × DC", font_size=24).move_to([3, 2, 0])
        self.play(Write(step1))

        step2 = Text("AD² = 4 × 6 = 24", font_size=24).move_to([3, 1, 0])
        self.play(Write(step2))
        self.wait(1)

        # 4. SONUC
        result = Text("AD = 2√6", font_size=28, color=YELLOW).move_to([3, -2, 0])
        self.play(Write(result))
        self.play(Circumscribe(result))
        self.wait(3)
```

SADECE Python kodu don - aciklama, markdown, yorum EKLEME.
"""

REVIEWER_PROMPT = """Sen Manim kod inceleyicisisin.

Bu kodu SIKI incele ve duzelt:

{code}

KONTROLLER:
1. Sinif adi MathSolution(Scene) mi?
2. MathTex/Tex var mi? → Text() ile degistir
3. np.array var mi? → [x, y, 0] ile degistir
4. Transform var mi? → FadeIn/FadeOut kullan
5. numpy import var mi? → Kaldir
6. construct(self) metodu var mi?
7. Geometri sol tarafta mi (x < 0)?
8. Hesaplamalar sag tarafta mi (x > 0)?
9. Sonunda self.wait() var mi?

CIKTI:
- Sorun yoksa: ONAYLANDI yazıp ayni kodu don
- Sorun varsa: DUZELTILMIS kodu don (aciklama EKLEME)

SADECE Python kodu don.
"""


# ============================================================================
# MAIN GENERATOR CLASS
# ============================================================================

class MathVideoGenerator:
    """
    Main video generation class.

    Uses Gemini for all AI operations and orchestrates the pipeline.
    """

    def __init__(self, config: Optional[Config] = None):
        self.config = config or Config()
        self.stats = PipelineStats()

        log.info("=" * 60)
        log.info("🎬 MATEMATIK VIDEO URETICI - ADK Pipeline")
        log.info("=" * 60)
        log.info(f"   Model: {self.config.model}")
        log.info(f"   Kalite: {self.config.video_quality}")
        log.info(f"   Max deneme: {self.config.max_code_retries}")

        # Setup Gemini client
        api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GOOGLE_API_KEY veya GEMINI_API_KEY bulunamadi")

        self.client = genai.Client(api_key=api_key)
        log.debug("Gemini client basariyla olusturuldu")

        # Setup output directory
        self.output_dir = Path(self.config.output_dir)
        self.output_dir.mkdir(exist_ok=True)
        log.debug(f"Cikti dizini: {self.output_dir}")

    def _call_gemini(self, prompt: str, image_path: Optional[str] = None, purpose: str = "API call") -> str:
        """Call Gemini with optional image input."""
        contents = []

        log.debug(f"📡 Gemini cagrisi: {purpose}")

        if image_path:
            image_path = Path(image_path)
            if image_path.exists():
                with open(image_path, "rb") as f:
                    image_data = base64.standard_b64encode(f.read()).decode("utf-8")

                mime_types = {
                    ".png": "image/png",
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".webp": "image/webp"
                }
                mime_type = mime_types.get(image_path.suffix.lower(), "image/png")

                contents.append(
                    types.Part.from_bytes(
                        data=base64.standard_b64decode(image_data),
                        mime_type=mime_type
                    )
                )
                log.debug(f"   Goruntu yuklendi: {image_path.name} ({mime_type})")

        contents.append(prompt)
        log.debug(f"   Prompt uzunlugu: {len(prompt)} karakter")

        start_time = time.time()
        response = self.client.models.generate_content(
            model=self.config.model,
            contents=contents
        )
        api_time = time.time() - start_time

        # Update stats
        self.stats.api_calls += 1
        self.stats.api_time += api_time

        result = response.text.strip()
        log.debug(f"   Yanit: {len(result)} karakter, {api_time:.2f}s")

        return result

    def analyze_question(self, image_path: str) -> str:
        """Extract question from image using vision."""
        log.info("")
        log.info("📷 FAZLAMA 1: SORU ANALIZI")
        log.info("-" * 40)

        with Timer("Soru analizi"):
            result = self._call_gemini(ANALYZER_PROMPT, image_path, purpose="Soru analizi")

        # Log preview of extracted question
        preview = result[:300].replace('\n', ' ')
        log.info(f"   Sonuc: {preview}...")

        return result

    def create_plan(self, question_data: str) -> dict:
        """Create structured animation plan for single scene."""
        log.info("")
        log.info("📋 FAZLAMA 2: ANIMASYON PLANLAMA (TEK SAHNE)")
        log.info("-" * 40)

        with Timer("Plan olusturma"):
            prompt = PLANNER_PROMPT.format(question_data=question_data)
            response = self._call_gemini(prompt, purpose="Plan olusturma")

        # Parse JSON
        try:
            # Remove markdown if present
            if "```json" in response:
                start = response.find("```json") + 7
                end = response.find("```", start)
                response = response[start:end].strip()
            elif response.startswith("```"):
                lines = response.split("\n")
                response = "\n".join(lines[1:-1])

            # Find JSON in response
            start = response.find('{')
            end = response.rfind('}') + 1
            if start != -1 and end > start:
                response = response[start:end]

            plan = json.loads(response)
        except (json.JSONDecodeError, TypeError) as e:
            log.warning(f"JSON parse hatasi: {e}")
            raise ValueError(f"Plan parse edilemedi: {e}")

        # Log plan details
        log.info(f"   Ozet: {plan.get('problem_summary_tr', 'N/A')[:100]}...")
        log.info(f"   Yaklasim: {plan.get('solution_approach_tr', 'N/A')[:100]}...")
        log.info(f"   Cevap: {plan.get('final_answer', 'N/A')}")

        phases = plan.get('animation_sequence', [])
        log.info(f"   Animasyon fazlari: {len(phases)}")
        for phase in phases:
            log.debug(f"      {phase.get('phase', '?')}. {phase.get('title_tr', 'N/A')}")

        return plan

    def generate_code(self, plan: dict) -> str:
        """Generate Manim code for the complete solution."""
        log.info("")
        log.info("💻 FAZLAMA 3: KOD URETIMI (TEK SAHNE)")
        log.info("-" * 40)

        with Timer("Kod uretimi"):
            prompt = CODER_PROMPT.format(plan=json.dumps(plan, ensure_ascii=False, indent=2))
            code = self._call_gemini(prompt, purpose="Kod uretimi")

        # Clean markdown if present
        if "```python" in code:
            start = code.find("```python") + 9
            end = code.find("```", start)
            if end > start:
                code = code[start:end].strip()
        elif code.startswith("```"):
            lines = code.split("\n")
            code = "\n".join(lines[1:-1])

        # Log code stats
        code_lines = code.split('\n')
        log.info(f"   Uretilen kod: {len(code_lines)} satir")

        return code

    def review_code(self, code: str) -> str:
        """Review and fix code."""
        log.debug(f"   Kod inceleniyor...")

        with Timer("Kod inceleme"):
            prompt = REVIEWER_PROMPT.format(code=code)
            response = self._call_gemini(prompt, purpose="Kod inceleme")

        # Clean markdown if present
        if "```python" in response:
            start = response.find("```python") + 9
            end = response.find("```", start)
            if end > start:
                response = response[start:end].strip()
        elif response.startswith("```"):
            lines = response.split("\n")
            response = "\n".join(lines[1:-1])

        # If approved, code might be after "ONAYLANDI"
        if "ONAYLANDI" in response:
            log.info(f"   ✅ Kod ONAYLANDI")
            return code

        log.info(f"   🔧 Kod DUZELTILDI")
        return response

    def render_scene(self, code: str) -> Optional[Path]:
        """Render the single scene with execution feedback loop."""
        log.info("")
        log.info("🎬 FAZLAMA 4: RENDER")
        log.info("-" * 40)

        self.stats.render_attempts += 1
        error_history = []

        for attempt in range(1, self.config.max_code_retries + 1):
            log.info(f"   Deneme {attempt}/{self.config.max_code_retries}")

            # Step 1: Validate syntax and patterns
            with Timer(f"Validation (deneme {attempt})"):
                validation = validate_manim_code(code)

            if not validation["valid"]:
                issues_preview = ', '.join(validation['issues'][:2])
                log.warning(f"      Validation hatasi: {issues_preview}")
                code = validation["fixed_code"]
                log.debug(f"      Otomatik duzeltme uygulandi")

                # Re-validate after auto-fix
                validation = validate_manim_code(code)
                if not validation["valid"]:
                    error_msg = "\n".join(validation["issues"])
                    log.warning(f"      Hala gecersiz, LLM'den duzeltme isteniyor...")
                    code = self._fix_code_with_feedback(code, error_msg, error_history)
                    continue

            log.debug(f"      Validation BASARILI")

            # Step 2: Try to render
            with Timer(f"Manim render (deneme {attempt})"):
                result = render_manim_code(
                    code=code,
                    output_dir=str(self.output_dir),
                    step_number=1,  # Single scene
                    quality=self.config.video_quality
                )

            if result["success"]:
                log.info(f"   ✅ RENDER BASARILI!")
                log.info(f"      Video: {result['video_path']}")
                self.stats.render_successes += 1
                return Path(result["video_path"])

            # Step 3: Render failed - feed error back to LLM
            error_msg = result["error"]
            log.error(f"      Render hatasi: {error_msg[:300]}...")

            # Track error to avoid loops
            error_summary = error_msg[:200]
            if error_summary in error_history:
                log.warning(f"      Ayni hata tekrar ediyor, farkli yaklasim deneniyor...")

            error_history.append(error_summary)

            if attempt < self.config.max_code_retries:
                log.info(f"      LLM'den duzeltme isteniyor...")
                code = self._fix_code_with_feedback(code, error_msg, error_history)

        log.error(f"   ❌ BASARISIZ: {self.config.max_code_retries} denemede render edilemedi")
        return None

    def _fix_code_with_feedback(self, code: str, error: str, error_history: list) -> str:
        """Ask LLM to fix code with detailed error feedback."""
        log.debug(f"      LLM kod duzeltme istegi gonderiliyor...")

        # Build context about previous errors
        history_context = ""
        if len(error_history) > 1:
            history_context = f"""
ONCEKI HATALAR (bunlari TEKRARLAMA):
{chr(10).join(f'- {e[:100]}' for e in error_history[-3:])}
"""
            log.debug(f"      Onceki hata sayisi: {len(error_history)}")

        fix_prompt = f"""Sen Manim v0.19 uzmanısin. Bu kod CALISMIYOR.

## HATA MESAJI
{error[:1000]}

## HATALI KOD
```python
{code}
```
{history_context}

## KRITIK KURALLAR
1. Sinif adi: MathSolution(Scene)
2. MathTex, Tex KULLANMA → Text() kullan
3. np.array KULLANMA → [x, y, 0] kullan
4. Transform KULLANMA → FadeIn/FadeOut kullan
5. numpy import ETME
6. Tum parantezleri KAPAT
7. construct(self) metodu OLMALI
8. Geometri SOL (x<0), hesaplamalar SAG (x>0)

## GOREV
Hatayi DUZELT ve CALISAN kodu don.
SADECE Python kodu don - aciklama, markdown EKLEME.
"""

        response = self._call_gemini(fix_prompt, purpose="Kod duzeltme")

        # Clean markdown if present
        if "```python" in response:
            start = response.find("```python") + 9
            end = response.find("```", start)
            if end > start:
                response = response[start:end].strip()
        elif "```" in response:
            lines = response.split("\n")
            cleaned = []
            in_code = False
            for line in lines:
                if line.strip().startswith("```"):
                    in_code = not in_code
                    continue
                if in_code or not line.strip().startswith("```"):
                    cleaned.append(line)
            response = "\n".join(cleaned)

        return response.strip()

    def add_narration(self, video_path: Path, narration: str) -> Optional[Path]:
        """Add Turkish TTS narration to video."""
        log.info("")
        log.info("🔊 FAZLAMA 5: SESLENDIRME")
        log.info("-" * 40)

        audio_path = video_path.parent / "narration.wav"

        # Generate audio
        with Timer("TTS uretimi"):
            audio_result = generate_turkish_audio(
                text=narration,
                output_path=str(audio_path),
                voice_name=self.config.tts_voice
            )

        if not audio_result["success"]:
            log.warning(f"   TTS hatasi: {audio_result['error']}")
            return video_path  # Return video without audio

        log.info(f"   Ses dosyasi olusturuldu: {audio_path}")

        # Add audio to video
        with Timer("Ses birlestirme"):
            result = add_audio_to_video(
                video_path=str(video_path),
                audio_path=str(audio_path)
            )

        if result["success"]:
            log.info(f"   ✅ Sesli video: {result['output_path']}")
            return Path(result["output_path"])
        else:
            log.warning(f"   Ses ekleme hatasi: {result['error']}")
            return video_path

    def generate(self, image_path: str) -> Path:
        """
        Generate complete video from question image using SINGLE SCENE approach.

        Args:
            image_path: Path to question image

        Returns:
            Path to final video
        """
        log.info("")
        log.info(f"📁 Goruntu: {image_path}")

        # Phase 1: Analyze
        question_data = self.analyze_question(image_path)

        # Phase 2: Plan (single scene)
        plan = self.create_plan(question_data)

        # Phase 3: Generate code (single scene)
        code = self.generate_code(plan)

        # Phase 3.5: Review code
        code = self.review_code(code)

        # Save code for debugging
        code_file = self.output_dir / "solution.py"
        code_file.write_text(code)
        log.debug(f"   Kod kaydedildi: {code_file}")

        # Phase 4: Render (single scene)
        video_path = self.render_scene(code)

        if not video_path:
            self.stats.steps_failed += 1
            self.stats.log_summary()
            raise RuntimeError("Video render edilemedi")

        self.stats.steps_completed += 1

        # Phase 5: Add narration
        narration = plan.get('full_narration_tr', '')
        if narration:
            video_path = self.add_narration(video_path, narration)

        # Copy final video to output root
        import shutil
        final_path = self.output_dir / "final_solution.mp4"
        shutil.copy(str(video_path), str(final_path))

        # Final summary
        log.info("")
        log.info("=" * 60)
        log.info(f"✅ BASARILI! Video: {final_path}")
        log.info("=" * 60)

        self.stats.log_summary()

        return final_path


# ============================================================================
# CLI ENTRY POINT
# ============================================================================

def main():
    """Main entry point."""
    if len(sys.argv) < 2:
        print("Kullanim:")
        print("  python main.py <goruntu_yolu>")
        print()
        print("Ornek:")
        print("  python main.py example_questions/image\\ copy\\ 7.png")
        sys.exit(1)

    image_path = sys.argv[1]

    if not Path(image_path).exists():
        log.error(f"Dosya bulunamadi: {image_path}")
        sys.exit(1)

    try:
        generator = MathVideoGenerator()
        final_video = generator.generate(image_path)
        log.info(f"Video basariyla olusturuldu: {final_video}")
    except Exception as e:
        log.exception(f"Pipeline hatasi: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
