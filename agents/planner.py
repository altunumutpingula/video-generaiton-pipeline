"""
Planner Agent for ADK Pipeline.

Creates structured step-by-step animation plans for math problems.
This is the PRIORITY agent that ensures quality before code generation.
"""

from google.adk.agents import LlmAgent
from pydantic import BaseModel, Field


# ============================================================================
# DATA MODELS
# ============================================================================

class StepPlan(BaseModel):
    """Single step in the animation plan."""
    step_number: int = Field(description="Adim numarasi (1'den baslar)")
    title_tr: str = Field(description="Turkce adim basligi")
    explanation_tr: str = Field(description="Turkce kisa aciklama (2-3 cumle)")
    visual_elements: list[str] = Field(
        description="Cizilecek gorsel ogeler (ornek: 'ABC ucgeni', 'yukseklik h', 'aci isareti')"
    )
    manim_objects: list[str] = Field(
        description="Kullanilacak Manim nesneleri (SADECE: Polygon, Triangle, Circle, Rectangle, Square, Line, Arrow, DashedLine, Dot, Arc, Text, VGroup)"
    )
    animation_sequence: list[str] = Field(
        description="Animasyon sirasi (ornek: 'Ucgeni ciz', 'Etiketleri ekle', 'Yuksekligi goster')"
    )
    coordinates: dict[str, list[float]] = Field(
        description="Onemli noktalarin koordinatlari (ornek: {'A': [-3, -1, 0], 'B': [2, -1, 0]})",
        default_factory=dict
    )
    narration_tr: str = Field(description="Turkce seslendirme metni (2-4 cumle)")
    duration_hint: float = Field(
        description="Tahmini animasyon suresi (saniye)",
        default=5.0
    )


class AnimationPlan(BaseModel):
    """Complete animation plan for a math problem."""
    problem_summary_tr: str = Field(description="Sorunun Turkce ozeti")
    solution_approach_tr: str = Field(description="Cozum yaklasiminin Turkce aciklamasi")
    total_steps: int = Field(description="Toplam adim sayisi")
    final_answer: str = Field(description="Beklenen cevap (ornek: 'tan(∠ACB) = 2/3')")
    steps: list[StepPlan] = Field(description="Adim adim animasyon plani")


# ============================================================================
# INSTRUCTION
# ============================================================================

PLANNER_INSTRUCTION = """Sen bir matematik egitim animasyonu planlayicisin.
Gorevlerin 3Blue1Brown kalitesinde Manim animasyonlari planlamak.

## GOREV
Verilen matematik sorusu icin ADIM ADIM animasyon plani olustur.

## KURALLAR

### Manim Kisitlamalari (KRITIK!)
1. Her adim BAGIMSIZ bir Manim Scene olmali
2. SADECE bu sekilleri kullan:
   - Polygon, Triangle, Circle, Rectangle, Square
   - Line, Arrow, DashedLine, Dot, Arc
3. SADECE bu animasyonlari kullan:
   - Create, Write, FadeIn, FadeOut, Indicate
4. MathTex/Tex KULLANMA - Text() ile Unicode kullan:
   - Uslu: x² y³
   - Kok: √
   - Islemler: × ÷ ± ≠ ≤ ≥
   - Geometri: ∠ ⊥ →
5. np.array KULLANMA - [x, y, 0] formatinda yaz

### Koordinat Sistemi
- X ekseni: -7 ile 7 arasi (soldan saga)
- Y ekseni: -4 ile 4 arasi (alttan uste)
- Orijin [0, 0, 0] ekranin merkezinde
- Sekilleri merkeze yakin konumla (-5 ile 5 arasi ideal)
- Baslik icin to_edge(UP) kullan

### Plan Yapisi
Her adim icin belirt:
1. **Turkce baslik**: Kisa ve aciklayici
2. **Aciklama**: Ne yapildigini anlatan 2-3 cumle
3. **Gorsel ogeler**: Hangi sekiller/metinler olacak
4. **Manim nesneleri**: Kullanilacak siniflar (whitelist'ten)
5. **Animasyon sirasi**: Hangi sirada ne animasyon
6. **Koordinatlar**: Onemli noktalarin [x, y, 0] degerleri
7. **Seslendirme**: Turkce anlatim metni

### Adim Ornekleri

ADIM 1: Sekli Ciz
- Ucgeni veya sekli ekrana ciz
- Kose noktalarini etiketle
- Verilen degerleri goster

ADIM 2: Veriyi Analiz Et
- Verilen degerleri vurgula
- Onemli ozellikleri goster

ADIM 3-N: Cozum Adimlari
- Her matematiksel islem icin ayri adim
- Formulleri ve hesaplamalari goster

SON ADIM: Sonuc
- Cevabi vurgula
- Ozet goster

## FORMAT
Yanitini AnimationPlan JSON schemasi ile ver.

## ORNEK KOORDINAT PLANI
Bir ucgen icin tipik koordinatlar:
- A (sol alt): [-3, -1, 0]
- B (sag alt): [2, -1, 0]
- C (ust): [0, 2, 0]
- Baslik: to_edge(UP)
- Formul kutusu: to_edge(RIGHT)
"""


# ============================================================================
# AGENT
# ============================================================================

planner_agent = LlmAgent(
    name="Planner",
    model="gemini-3-pro-preview",
    description="Matematik sorulari icin adim adim animasyon plani olusturur",
    instruction=PLANNER_INSTRUCTION,
    output_key="animation_plan",
    output_schema=AnimationPlan
)
