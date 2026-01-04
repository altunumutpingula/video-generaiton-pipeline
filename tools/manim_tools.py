"""
Manim Tools for ADK Pipeline.

Provides validation, auto-fix, and rendering capabilities for Manim code.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Tuple


# ============================================================================
# MANIM CODE VALIDATOR (ported from original manim_validator.py)
# ============================================================================

class ManimCodeValidator:
    """Validates Manim code and auto-fixes common issues."""

    # Forbidden patterns that cause errors
    FORBIDDEN_PATTERNS = [
        ('MathTex', 'LaTeX MathTex not supported - use Text()'),
        ('Tex(', 'LaTeX Tex not supported - use Text()'),
        ('TransformFromCopy', 'TransformFromCopy not allowed - use FadeIn/FadeOut'),
        ('ReplacementTransform', 'ReplacementTransform not allowed - use FadeIn/FadeOut'),
        ('Transform(', 'Transform not allowed - use FadeIn/FadeOut'),
        ('np.array', 'np.array not allowed - use [x, y, 0] directly'),
        ('SVGMobject', 'SVGMobject not allowed'),
        ('ImageMobject', 'ImageMobject not allowed - redraw shapes'),
        ('from numpy', 'numpy import not allowed'),
        ('import numpy', 'numpy import not allowed'),
    ]

    # Allowed classes (for documentation)
    ALLOWED_SHAPES = [
        'Polygon', 'Triangle', 'Circle', 'Rectangle', 'Square',
        'Line', 'Arrow', 'Dot', 'Arc', 'Ellipse', 'RegularPolygon',
        'RightAngle', 'Angle', 'DoubleArrow', 'DashedLine'
    ]

    ALLOWED_ANIMATIONS = [
        'Create', 'Write', 'FadeIn', 'FadeOut', 'Indicate',
        'Circumscribe', 'ShowCreation', 'DrawBorderThenFill',
        'GrowFromCenter', 'GrowArrow', 'SpinInFromNothing'
    ]

    ALLOWED_COLORS = [
        'WHITE', 'BLUE', 'RED', 'GREEN', 'YELLOW', 'ORANGE',
        'PURPLE', 'PINK', 'TEAL', 'GOLD', 'MAROON', 'GRAY', 'GREY'
    ]

    def validate(self, code: str) -> Tuple[bool, list[str]]:
        """
        Validate Manim code for forbidden patterns and syntax errors.

        Returns:
            Tuple of (is_valid, list_of_issues)
        """
        issues = []

        # Check Python syntax first
        try:
            import ast
            ast.parse(code)
        except SyntaxError as e:
            issues.append(f"SYNTAX HATASI: Satir {e.lineno}: {e.msg}")

        for pattern, message in self.FORBIDDEN_PATTERNS:
            if pattern in code:
                issues.append(f"HATA: {message}")

        # Check for required Scene class (accepts AdimX or MathSolution)
        if 'class' not in code or '(Scene)' not in code:
            issues.append("HATA: Scene sinifi eksik (class AdimX(Scene) veya class MathSolution(Scene) olmali)")

        # Check for construct method
        if 'def construct(self)' not in code:
            issues.append("HATA: construct(self) metodu eksik")

        is_valid = len(issues) == 0
        return is_valid, issues

    def auto_fix(self, code: str) -> str:
        """
        Automatically fix common issues in Manim code.

        Returns:
            Fixed code string
        """
        fixed = code

        # Replace MathTex/Tex with Text
        fixed = re.sub(r'MathTex\s*\(', 'Text(', fixed)
        fixed = re.sub(r'Tex\s*\(', 'Text(', fixed)

        # Replace np.array with direct list
        fixed = re.sub(r'np\.array\s*\(\s*\[', '[', fixed)
        fixed = re.sub(r'\]\s*\)', ']', fixed)

        # Replace Transform variants with FadeIn pattern
        fixed = re.sub(
            r'self\.play\s*\(\s*Transform\s*\([^)]+,\s*([^)]+)\)\s*\)',
            r'self.play(FadeIn(\1))',
            fixed
        )

        # Remove numpy imports
        fixed = re.sub(r'import numpy.*\n', '', fixed)
        fixed = re.sub(r'from numpy.*\n', '', fixed)

        # Ensure proper import
        if 'from manim import *' not in fixed:
            fixed = 'from manim import *\n\n' + fixed

        # Try to fix unbalanced parentheses on lines
        lines = fixed.split('\n')
        fixed_lines = []
        for line in lines:
            # Count parentheses
            open_count = line.count('(')
            close_count = line.count(')')
            # If line ends with an expression and has unbalanced parens, add closing ones
            if open_count > close_count and not line.rstrip().endswith(':'):
                line = line.rstrip() + ')' * (open_count - close_count)
            fixed_lines.append(line)
        fixed = '\n'.join(fixed_lines)

        return fixed


# Global validator instance
_validator = ManimCodeValidator()


# ============================================================================
# ADK TOOL FUNCTIONS
# ============================================================================

def validate_manim_code(code: str) -> dict:
    """
    Validate Manim code against whitelist rules.

    Args:
        code: The Manim code to validate

    Returns:
        Dictionary with validation results:
        - valid: bool
        - issues: list of issue strings
        - fixed_code: auto-fixed version if invalid
    """
    is_valid, issues = _validator.validate(code)

    result = {
        "valid": is_valid,
        "issues": issues,
    }

    if not is_valid:
        result["fixed_code"] = _validator.auto_fix(code)
    else:
        result["fixed_code"] = code

    return result


def auto_fix_manim_code(code: str) -> dict:
    """
    Auto-fix common issues in Manim code.

    Args:
        code: The Manim code to fix

    Returns:
        Dictionary with:
        - fixed_code: the corrected code
        - changes_made: list of changes applied
    """
    original = code
    fixed = _validator.auto_fix(code)

    changes = []
    if 'MathTex' in original and 'MathTex' not in fixed:
        changes.append("MathTex -> Text")
    if 'np.array' in original and 'np.array' not in fixed:
        changes.append("np.array -> direct list")
    if 'Transform(' in original and 'Transform(' not in fixed:
        changes.append("Transform -> FadeIn")
    if 'numpy' in original and 'numpy' not in fixed:
        changes.append("Removed numpy import")
    if 'from manim import *' in fixed and 'from manim import *' not in original:
        changes.append("Added manim import")

    return {
        "fixed_code": fixed,
        "changes_made": changes
    }


def render_manim_code(
    code: str,
    output_dir: str,
    step_number: int,
    quality: str = "low"
) -> dict:
    """
    Execute Manim code and return video path or error.

    Args:
        code: The Manim code to render
        output_dir: Directory to save output
        step_number: Step number for naming
        quality: Render quality ("low", "medium", "high")

    Returns:
        Dictionary with:
        - success: bool
        - video_path: path to rendered video (if success)
        - error: error message (if failed)
    """
    step_dir = Path(output_dir) / f"step_{step_number}"
    step_dir.mkdir(parents=True, exist_ok=True)

    # Clean previous media to avoid conflicts
    media_dir = step_dir / "media"
    if media_dir.exists():
        import shutil
        shutil.rmtree(media_dir)

    code_file = step_dir / "scene.py"

    # Ensure import
    if 'from manim import *' not in code:
        code = 'from manim import *\n\n' + code

    code_file.write_text(code)

    # Ensure file is flushed to disk
    time.sleep(0.1)

    # Extract class name
    match = re.search(r'class\s+(\w+)\s*\(\s*Scene\s*\)', code)
    if not match:
        return {
            "success": False,
            "error": "Scene sinifi bulunamadi. 'class AdimX(Scene):' formatinda olmali."
        }

    class_name = match.group(1)

    # Quality flags
    quality_flags = {
        "low": "-ql",      # 480p15
        "medium": "-qm",   # 720p30
        "high": "-qh"      # 1080p60
    }
    quality_flag = quality_flags.get(quality, "-ql")

    # Run manim using current Python interpreter (ensures venv is used)
    # Use absolute paths to avoid cwd-related path issues
    cmd = [
        sys.executable, "-m", "manim",
        quality_flag,
        "--media_dir", str((step_dir / "media").resolve()),
        str(code_file.resolve()),
        class_name
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,  # 2 minute timeout
            cwd=str(step_dir),
            env={**os.environ}  # Inherit full environment
        )
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "error": "Render zaman asimina ugradi (2 dakika). Kod cok karmasik olabilir."
        }

    # Debug: write full error to log file for diagnosis
    if result.returncode != 0:
        debug_log = step_dir / "render_debug.log"
        with open(debug_log, 'w') as f:
            f.write(f"Command: {' '.join(cmd)}\n")
            f.write(f"Return code: {result.returncode}\n")
            f.write(f"CWD: {step_dir}\n")
            f.write(f"Python: {sys.executable}\n")
            f.write(f"\n=== STDERR ===\n{result.stderr}\n")
            f.write(f"\n=== STDOUT ===\n{result.stdout}\n")

    if result.returncode == 0:
        # Find the video file
        quality_dirs = {
            "low": "480p15",
            "medium": "720p30",
            "high": "1080p60"
        }
        video_dir = step_dir / "media" / "videos" / "scene" / quality_dirs.get(quality, "480p15")
        videos = list(video_dir.glob("*.mp4"))

        if videos:
            return {
                "success": True,
                "video_path": str(videos[0])
            }
        else:
            return {
                "success": False,
                "error": "Render basarili ancak video dosyasi bulunamadi."
            }

    # Extract useful error info
    error_msg = result.stderr[:2000] if result.stderr else "Bilinmeyen hata"

    # Parse common errors for better feedback
    if "NameError" in error_msg:
        error_msg = f"NameError: Tanimlanmamis degisken veya sinif. {error_msg[:500]}"
    elif "SyntaxError" in error_msg:
        error_msg = f"SyntaxError: Python sozdizimi hatasi. {error_msg[:500]}"
    elif "AttributeError" in error_msg:
        error_msg = f"AttributeError: Gecersiz ozellik veya metod. {error_msg[:500]}"

    return {
        "success": False,
        "error": error_msg
    }


# ============================================================================
# MANIM WHITELIST PROMPT (for coder agent)
# ============================================================================

MANIM_WHITELIST_PROMPT = """
=== MANIM KOD URETIM KURALLARI - SIKI WHITELIST ===

SADECE bu siniflari ve metodlari kullan. Baska bir sey HATA verir:

IZINLI SEKILLER:
- Polygon(nokta1, nokta2, nokta3, ..., color=RENK) - cokgen
- Triangle(color=RENK) - eskenar ucgen
- Circle(radius=1, color=RENK) - daire
- Rectangle(width=2, height=1, color=RENK) - dikdortgen
- Square(side_length=1, color=RENK) - kare
- Line(baslangic, bitis, color=RENK) - cizgi
- Arrow(baslangic, bitis, color=RENK) - ok
- DoubleArrow(baslangic, bitis, color=RENK) - cift ok
- DashedLine(baslangic, bitis, color=RENK) - kesikli cizgi
- Dot(nokta, color=RENK) - nokta
- Arc(radius=1, start_angle=0, angle=PI/2, color=RENK) - yay
- Ellipse(width=2, height=1, color=RENK) - elips
- RegularPolygon(n=6, color=RENK) - duzgun cokgen
- Angle(cizgi1, cizgi2, radius=0.5) - aci yayı
- RightAngle(cizgi1, cizgi2, length=0.3) - dik aci isareti

IZINLI METIN (LATEX YOK!):
- Text("metin", font_size=24, color=RENK) - TUM metinler boyle olmali
- Unicode kullan: x² y³ √ × ÷ ± ≠ ≤ ≥ → ∠ ⊥ ₀₁₂₃₄₅₆₇₈₉

IZINLI GRUPLAR:
- VGroup(nesne1, nesne2, ...) - dikey gruplama
- Group(nesne1, nesne2, ...) - genel gruplama

IZINLI ANIMASYONLAR:
- Create(nesne) - sekil ciz
- Write(metin) - metin yaz
- FadeIn(nesne) - belir
- FadeOut(nesne) - kaybol
- Indicate(nesne) - vurgula
- Circumscribe(nesne) - etrafinda daire ciz
- GrowFromCenter(nesne) - merkezden buyut
- GrowArrow(ok) - ok buyut
- DrawBorderThenFill(nesne) - kenar ciz sonra doldur

IZINLI RENKLER:
- WHITE, BLUE, RED, GREEN, YELLOW, ORANGE, PURPLE, PINK, TEAL, GOLD, MAROON, GRAY

IZINLI KONUMLAMA:
- .move_to([x, y, 0]) - koordinata tasi
- .next_to(diger, UP/DOWN/LEFT/RIGHT) - digerne gore konumla
- .to_edge(UP/DOWN/LEFT/RIGHT) - kenara tasi
- .shift(UP/DOWN/LEFT/RIGHT * miktar) - kaydir
- .scale(faktor) - olcekle
- .rotate(aci) - dondur
- .arrange(DOWN, buff=0.3) - grup icerigini duz

KOORDINAT SISTEMI:
- Orijin: [0, 0, 0] merkezde
- X araligi: -7 ile 7 (soldan saga)
- Y araligi: -4 ile 4 (alttan uste)
- Basit liste kullan: [x, y, 0] - np.array KULLANMA

YASAK - HATA VERIR:
- MathTex, Tex (LaTeX desteklenmiyor - Text kullan)
- Transform, TransformFromCopy, ReplacementTransform (FadeOut/FadeIn kullan)
- np.array ([x, y, 0] direkt kullan)
- SVGMobject, ImageMobject (sekilleri sifirdan ciz)
- import numpy, from numpy
"""
