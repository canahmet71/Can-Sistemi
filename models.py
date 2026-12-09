"""Data models, grade scales, and default parameter definitions for the bell-curve and GPA tools."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


METHOD_LABELS: dict[str, str] = {
    "yok_t_score": "YÖK T-Skoru (Sınıf Düzeyli)",
    "fixed_t_score": "Sabit T-Skoru Eşikleri",
    "z_score": "Z-Skoru (Standart Sapma Dilimi)",
    "percentile": "Yüzdelik Dilim (Kota Çanı)",
    "absolute": "Mutlak Değerlendirme",
}

ROUNDING_LABELS: dict[str, str] = {
    "none": "Yuvarlama Yok (Tam)",
    "round_2": "2 Ondalık (Akademik)",
    "round_int": "Tam Sayı (0.5 Yukarı)",
    "ceil": "Yukarı Tam Sayı (Tavan)",
}

DDOF_LABELS: dict[int, str] = {
    1: "Örneklem (N - 1)",
    0: "Popülasyon (N)",
}


@dataclass(frozen=True)
class GradeScalePreset:
    key: str
    name: str
    letters: tuple[str, ...]
    passing_letters: tuple[str, ...]
    conditional_letters: tuple[str, ...]
    failing_letters: tuple[str, ...]
    gpa_points: dict[str, float]
    base_t_cutoffs: dict[str, float]
    fixed_t_cutoffs: dict[str, float]
    z_cutoffs: dict[str, float]
    percentile_cutoffs: dict[str, float]
    absolute_cutoffs: dict[str, float]

    @property
    def cutoff_letters(self) -> tuple[str, ...]:
        """Letters that require an upper/lower threshold (all except the lowest failing grade)."""
        return self.letters[:-1]

    @property
    def lowest_letter(self) -> str:
        return self.letters[-1]


GRADE_SCALES: dict[str, GradeScalePreset] = {
    "tr_9": GradeScalePreset(
        key="tr_9",
        name="Standart TR 9'lu (AA–FF, FD Var)",
        letters=("AA", "BA", "BB", "CB", "CC", "DC", "DD", "FD", "FF"),
        passing_letters=("AA", "BA", "BB", "CB", "CC"),
        conditional_letters=("DC", "DD"),
        failing_letters=("FD", "FF"),
        gpa_points={
            "AA": 4.0,
            "BA": 3.5,
            "BB": 3.0,
            "CB": 2.5,
            "CC": 2.0,
            "DC": 1.5,
            "DD": 1.0,
            "FD": 0.5,
            "FF": 0.0,
        },
        base_t_cutoffs={
            "AA": 65.0,
            "BA": 60.0,
            "BB": 55.0,
            "CB": 50.0,
            "CC": 45.0,
            "DC": 40.0,
            "DD": 35.0,
            "FD": 30.0,
        },
        fixed_t_cutoffs={
            "AA": 65.0,
            "BA": 60.0,
            "BB": 55.0,
            "CB": 50.0,
            "CC": 45.0,
            "DC": 40.0,
            "DD": 35.0,
            "FD": 30.0,
        },
        z_cutoffs={
            "AA": 1.5,
            "BA": 1.0,
            "BB": 0.5,
            "CB": 0.0,
            "CC": -0.5,
            "DC": -1.0,
            "DD": -1.5,
            "FD": -2.0,
        },
        percentile_cutoffs={
            "AA": 10.0,
            "BA": 20.0,
            "BB": 35.0,
            "CB": 50.0,
            "CC": 70.0,
            "DC": 80.0,
            "DD": 90.0,
            "FD": 95.0,
        },
        absolute_cutoffs={
            "AA": 90.0,
            "BA": 85.0,
            "BB": 80.0,
            "CB": 75.0,
            "CC": 70.0,
            "DC": 65.0,
            "DD": 60.0,
            "FD": 50.0,
        },
    ),
    "tr_8": GradeScalePreset(
        key="tr_8",
        name="TR 8'li (AA–FF, FD Yok / ODTÜ-İTÜ)",
        letters=("AA", "BA", "BB", "CB", "CC", "DC", "DD", "FF"),
        passing_letters=("AA", "BA", "BB", "CB", "CC"),
        conditional_letters=("DC", "DD"),
        failing_letters=("FF",),
        gpa_points={
            "AA": 4.0,
            "BA": 3.5,
            "BB": 3.0,
            "CB": 2.5,
            "CC": 2.0,
            "DC": 1.5,
            "DD": 1.0,
            "FF": 0.0,
        },
        base_t_cutoffs={
            "AA": 65.0,
            "BA": 60.0,
            "BB": 55.0,
            "CB": 50.0,
            "CC": 45.0,
            "DC": 40.0,
            "DD": 35.0,
        },
        fixed_t_cutoffs={
            "AA": 65.0,
            "BA": 60.0,
            "BB": 55.0,
            "CB": 50.0,
            "CC": 45.0,
            "DC": 40.0,
            "DD": 35.0,
        },
        z_cutoffs={
            "AA": 1.5,
            "BA": 1.0,
            "BB": 0.5,
            "CB": 0.0,
            "CC": -0.5,
            "DC": -1.0,
            "DD": -1.5,
        },
        percentile_cutoffs={
            "AA": 10.0,
            "BA": 20.0,
            "BB": 35.0,
            "CB": 55.0,
            "CC": 75.0,
            "DC": 85.0,
            "DD": 92.0,
        },
        absolute_cutoffs={
            "AA": 90.0,
            "BA": 85.0,
            "BB": 80.0,
            "CB": 75.0,
            "CC": 70.0,
            "DC": 65.0,
            "DD": 60.0,
        },
    ),
    "intl_11": GradeScalePreset(
        key="intl_11",
        name="Artı / Eksi 11'li (A, A-, B+, ..., F)",
        letters=("A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "F"),
        passing_letters=("A", "A-", "B+", "B", "B-", "C+", "C"),
        conditional_letters=("C-", "D+", "D"),
        failing_letters=("F",),
        gpa_points={
            "A": 4.0,
            "A-": 3.7,
            "B+": 3.3,
            "B": 3.0,
            "B-": 2.7,
            "C+": 2.3,
            "C": 2.0,
            "C-": 1.7,
            "D+": 1.3,
            "D": 1.0,
            "F": 0.0,
        },
        base_t_cutoffs={
            "A": 66.0,
            "A-": 62.0,
            "B+": 58.0,
            "B": 54.0,
            "B-": 50.0,
            "C+": 46.0,
            "C": 42.0,
            "C-": 38.0,
            "D+": 34.0,
            "D": 30.0,
        },
        fixed_t_cutoffs={
            "A": 66.0,
            "A-": 62.0,
            "B+": 58.0,
            "B": 54.0,
            "B-": 50.0,
            "C+": 46.0,
            "C": 42.0,
            "C-": 38.0,
            "D+": 34.0,
            "D": 30.0,
        },
        z_cutoffs={
            "A": 1.6,
            "A-": 1.2,
            "B+": 0.8,
            "B": 0.4,
            "B-": 0.0,
            "C+": -0.4,
            "C": -0.8,
            "C-": -1.2,
            "D+": -1.6,
            "D": -2.0,
        },
        percentile_cutoffs={
            "A": 8.0,
            "A-": 16.0,
            "B+": 28.0,
            "B": 42.0,
            "B-": 56.0,
            "C+": 70.0,
            "C": 80.0,
            "C-": 88.0,
            "D+": 93.0,
            "D": 96.0,
        },
        absolute_cutoffs={
            "A": 90.0,
            "A-": 85.0,
            "B+": 80.0,
            "B": 75.0,
            "B-": 70.0,
            "C+": 65.0,
            "C": 60.0,
            "C-": 55.0,
            "D+": 50.0,
            "D": 45.0,
        },
    ),
}


@dataclass
class YokLevelBand:
    name: str
    min_mean: float
    t_offset: float


DEFAULT_YOK_BANDS: list[YokLevelBand] = [
    YokLevelBand("Mükemmel", 70.0, -6.0),
    YokLevelBand("Çok İyi", 62.5, -4.0),
    YokLevelBand("İyi", 57.5, -2.0),
    YokLevelBand("Ortanın Üstü", 52.5, 0.0),
    YokLevelBand("Orta", 47.5, 2.0),
    YokLevelBand("Zayıf", 42.5, 4.0),
    YokLevelBand("Kötü", 0.0, 6.0),
]


def default_yok_bands_copy() -> list[YokLevelBand]:
    return [YokLevelBand(b.name, b.min_mean, b.t_offset) for b in DEFAULT_YOK_BANDS]


@dataclass(frozen=True)
class ParamSpec:
    key: str
    label: str
    category: str
    kind: str  # "float", "int", "bool", "choice"
    default: Any
    tooltip: str
    min_val: float = 0.0
    max_val: float = 100.0
    step: float = 1.0
    unit: str = ""
    choices: dict[Any, str] = field(default_factory=dict)


PARAM_SPECS: tuple[ParamSpec, ...] = (
    # Temel Yöntem & İstatistik
    ParamSpec(
        key="method",
        label="Çan Hesaplama Yöntemi",
        category="Temel & İstatistik",
        kind="choice",
        default="yok_t_score",
        choices=METHOD_LABELS,
        tooltip="Harf notlarının hesaplanmasında kullanılacak matematiksel yöntem.",
    ),
    ParamSpec(
        key="grade_scale",
        label="Harf Notu Ölçeği",
        category="Temel & İstatistik",
        kind="choice",
        default="tr_9",
        choices={k: v.name for k, v in GRADE_SCALES.items()},
        tooltip="Üniversitenizin kullandığı harf notu sistemi (9'lu, FD'siz 8'li veya Artı/Eksi).",
    ),
    ParamSpec(
        key="t_mean",
        label="T-Skoru Merkez Değeri",
        category="Temel & İstatistik",
        kind="float",
        default=50.0,
        min_val=10.0,
        max_val=90.0,
        step=1.0,
        tooltip="T = Merkez + Ölçek × Z formülündeki merkez değeri (standart: 50).",
    ),
    ParamSpec(
        key="t_scale",
        label="T-Skoru Ölçek Katsayısı",
        category="Temel & İstatistik",
        kind="float",
        default=10.0,
        min_val=1.0,
        max_val=50.0,
        step=1.0,
        tooltip="T = Merkez + Ölçek × Z formülündeki standart sapma çarpanı (standart: 10).",
    ),
    ParamSpec(
        key="ddof",
        label="Standart Sapma Paydası",
        category="Temel & İstatistik",
        kind="choice",
        default=1,
        choices=DDOF_LABELS,
        tooltip="Sınıf listesi modunda standart sapmanın N-1 (örneklem) veya N (popülasyon) ile hesaplanması.",
    ),
    ParamSpec(
        key="min_std",
        label="Minimum Standart Sapma Tabanı",
        category="Temel & İstatistik",
        kind="float",
        default=1.0,
        min_val=0.01,
        max_val=30.0,
        step=0.5,
        tooltip="Standart sapma sıfıra çok yaklaşırsa aşırı T-skoru sıçramasını önleyen alt sınır.",
    ),
    ParamSpec(
        key="rounding_mode",
        label="Not Yuvarlama Kuralı",
        category="Temel & İstatistik",
        kind="choice",
        default="round_2",
        choices=ROUNDING_LABELS,
        tooltip="Ham not hesaplanırken uygulanacak yuvarlama kuralı.",
    ),
    ParamSpec(
        key="round_t_score",
        label="T-Skorunu da Yuvarla",
        category="Temel & İstatistik",
        kind="bool",
        default=False,
        tooltip="Aktifse eşik karşılaştırmasından önce T-skoru da seçili yuvarlama kuralına göre yuvarlanır.",
    ),
    # Barajlar & Koruma Kuralları
    ParamSpec(
        key="hbn_min_limit",
        label="Ham Not Alt Limiti (BDAL)",
        category="Barajlar & Kurallar",
        kind="float",
        default=15.0,
        min_val=0.0,
        max_val=80.0,
        step=1.0,
        unit="puan",
        tooltip="Bu puanın altındakiler ortalamaya/sapmaya katılmaz ve doğrudan en düşük notu (FF) alır. 0 = devre dışı.",
    ),
    ParamSpec(
        key="final_min_limit",
        label="Final Sınavı Barajı",
        category="Barajlar & Kurallar",
        kind="float",
        default=35.0,
        min_val=0.0,
        max_val=80.0,
        step=1.0,
        unit="puan",
        tooltip="Final notu biliniyorsa bu puanın altında kalanlar çan kurtarsa bile FF alır. 0 = devre dışı.",
    ),
    ParamSpec(
        key="include_final_fail_in_stats",
        label="Final Barajı Altındakiler Ortalamaya Girsin",
        category="Barajlar & Kurallar",
        kind="bool",
        default=False,
        tooltip="Aktifse final barajını geçemeyen öğrenciler sınıf ortalaması ve standart sapmasına dahil edilir.",
    ),
    ParamSpec(
        key="min_students",
        label="Bağıl Sistem Min. Öğrenci Sayısı",
        category="Barajlar & Kurallar",
        kind="int",
        default=10,
        min_val=0,
        max_val=200,
        step=1,
        unit="kişi",
        tooltip="İstatistiğe giren öğrenci sayısı bunun altındaysa otomatik Mutlak Değerlendirme uygulanır. 0 = devre dışı.",
    ),
    ParamSpec(
        key="high_mean_absolute_cutoff",
        label="Mutlaka Geçiş Üst Ortalama Sınırı",
        category="Barajlar & Kurallar",
        kind="float",
        default=80.0,
        min_val=0.0,
        max_val=100.0,
        step=1.0,
        unit="puan",
        tooltip="YÖK yönteminde sınıf ortalaması bu değere ulaştığında otomatik Mutlak Değerlendirmeye geçilir. 0 = devre dışı.",
    ),
    ParamSpec(
        key="passing_raw_floor",
        label="Mutlak Geçme Tabanı (Min. Ham Not)",
        category="Barajlar & Kurallar",
        kind="float",
        default=0.0,
        min_val=0.0,
        max_val=80.0,
        step=1.0,
        unit="puan",
        tooltip="Ham notu bu değerin altında kalan öğrenci çana göre geçer harf tutsa bile kalır. 0 = devre dışı.",
    ),
    ParamSpec(
        key="direct_aa_enabled",
        label="Doğrudan En Yüksek Harf (AA) Eşiği Aktif",
        category="Barajlar & Kurallar",
        kind="bool",
        default=False,
        tooltip="Aktifse aşağıdaki eşik puanına ulaşan öğrenciler çan ne olursa olsun doğrudan AA (en üst harf) alır.",
    ),
    ParamSpec(
        key="direct_aa_threshold",
        label="Doğrudan En Yüksek Harf (AA) Eşiği",
        category="Barajlar & Kurallar",
        kind="float",
        default=85.0,
        min_val=50.0,
        max_val=100.0,
        step=1.0,
        unit="puan",
        tooltip="Üstteki seçenek açıkken bu puan ve üzeri alanlara garanti en üst harf notu verilir.",
    ),
    ParamSpec(
        key="never_worse_than_absolute",
        label="Çan Mutlak Notu Düşüremesin",
        category="Barajlar & Kurallar",
        kind="bool",
        default=False,
        tooltip="Aktifse çan sistemi öğrencinin mutlak değerlendirmede alacağı harften daha düşük bir harf veremez.",
    ),
    # Ağırlıklar & Manuel İstatistik Varsayılanları
    ParamSpec(
        key="w_midterm",
        label="Vize Ağırlığı",
        category="Sınav & Manuel Varsayılanlar",
        kind="float",
        default=40.0,
        min_val=0.0,
        max_val=100.0,
        step=5.0,
        unit="%",
        tooltip="Vize+Final giriş modunda vizenin dönem sonu notuna ağırlığı.",
    ),
    ParamSpec(
        key="w_final",
        label="Final Ağırlığı",
        category="Sınav & Manuel Varsayılanlar",
        kind="float",
        default=60.0,
        min_val=0.0,
        max_val=100.0,
        step=5.0,
        unit="%",
        tooltip="Vize+Final giriş modunda finalin dönem sonu notuna ağırlığı.",
    ),
    ParamSpec(
        key="w_extra",
        label="Ödev / Quiz / Proje Ağırlığı",
        category="Sınav & Manuel Varsayılanlar",
        kind="float",
        default=0.0,
        min_val=0.0,
        max_val=100.0,
        step=5.0,
        unit="%",
        tooltip="Vize+Final giriş modunda ödev/quiz/proje bileşeninin ağırlığı.",
    ),
    ParamSpec(
        key="manual_mean",
        label="Manuel Sınıf Ortalaması (μ)",
        category="Sınav & Manuel Varsayılanlar",
        kind="float",
        default=55.0,
        min_val=0.0,
        max_val=100.0,
        step=0.5,
        unit="puan",
        tooltip="Tek öğrenci (manuel istatistik) modunda kullanılan sınıf ortalaması.",
    ),
    ParamSpec(
        key="manual_std",
        label="Manuel Standart Sapma (σ)",
        category="Sınav & Manuel Varsayılanlar",
        kind="float",
        default=15.0,
        min_val=0.1,
        max_val=50.0,
        step=0.5,
        unit="puan",
        tooltip="Tek öğrenci (manuel istatistik) modunda kullanılan standart sapma.",
    ),
    ParamSpec(
        key="manual_student_count",
        label="Manuel Sınıftaki Öğrenci Sayısı",
        category="Sınav & Manuel Varsayılanlar",
        kind="int",
        default=40,
        min_val=1,
        max_val=1000,
        step=1,
        unit="kişi",
        tooltip="Manuel modda minimum öğrenci sayısı kuralının kontrolü için kullanılan sınıf mevcudu.",
    ),
)

PARAM_SPEC_MAP: dict[str, ParamSpec] = {spec.key: spec for spec in PARAM_SPECS}


@dataclass
class BellCurveConfig:
    method: str = "yok_t_score"
    grade_scale: str = "tr_9"
    t_mean: float = 50.0
    t_scale: float = 10.0
    ddof: int = 1
    min_std: float = 1.0
    rounding_mode: str = "round_2"
    round_t_score: bool = False
    hbn_min_limit: float = 15.0
    final_min_limit: float = 35.0
    include_final_fail_in_stats: bool = False
    min_students: int = 10
    high_mean_absolute_cutoff: float = 80.0
    passing_raw_floor: float = 0.0
    direct_aa_enabled: bool = False
    direct_aa_threshold: float = 85.0
    never_worse_than_absolute: bool = False
    w_midterm: float = 40.0
    w_final: float = 60.0
    w_extra: float = 0.0
    manual_mean: float = 55.0
    manual_std: float = 15.0
    manual_student_count: int = 40

    yok_bands: list[YokLevelBand] = field(default_factory=default_yok_bands_copy)
    base_t_cutoffs: dict[str, float] = field(default_factory=dict)
    fixed_t_cutoffs: dict[str, float] = field(default_factory=dict)
    z_cutoffs: dict[str, float] = field(default_factory=dict)
    percentile_cutoffs: dict[str, float] = field(default_factory=dict)
    absolute_cutoffs: dict[str, float] = field(default_factory=dict)
    gpa_points: dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.sync_scale_defaults(preserve_existing=True)

    def get_scale(self) -> GradeScalePreset:
        return GRADE_SCALES.get(self.grade_scale, GRADE_SCALES["tr_9"])

    def sync_scale_defaults(self, preserve_existing: bool = False) -> None:
        """Populate cutoff dicts and GPA points from the active grade scale."""
        scale = self.get_scale()
        cutoff_fields = (
            ("base_t_cutoffs", scale.base_t_cutoffs),
            ("fixed_t_cutoffs", scale.fixed_t_cutoffs),
            ("z_cutoffs", scale.z_cutoffs),
            ("percentile_cutoffs", scale.percentile_cutoffs),
            ("absolute_cutoffs", scale.absolute_cutoffs),
        )
        for field_name, defaults in cutoff_fields:
            current = getattr(self, field_name)
            if preserve_existing and set(current.keys()) == set(scale.cutoff_letters):
                continue
            setattr(self, field_name, dict(defaults))

        if not (preserve_existing and set(self.gpa_points.keys()) == set(scale.letters)):
            self.gpa_points = dict(scale.gpa_points)

    def reset_scalar(self, key: str) -> Any:
        spec = PARAM_SPEC_MAP[key]
        setattr(self, key, spec.default)
        if key == "grade_scale":
            self.sync_scale_defaults(preserve_existing=False)
        return spec.default

    def reset_all(self) -> None:
        for spec in PARAM_SPECS:
            setattr(self, spec.key, spec.default)
        self.yok_bands = default_yok_bands_copy()
        self.sync_scale_defaults(preserve_existing=False)


@dataclass
class StudentEntry:
    name: str
    raw_score: float
    final_score: float | None = None
    absent: bool = False
    midterm: float | None = None   # None + extra None => raw_score is entered directly
    extra: float | None = None     # Ödev / Quiz / Proje

    @property
    def uses_components(self) -> bool:
        return self.midterm is not None or self.extra is not None


@dataclass
class GpaCourse:
    name: str
    credits: float
    letter: str
    points: float
    old_letter: str = "Yok"
    old_points: float | None = None
    exempt: bool = False
