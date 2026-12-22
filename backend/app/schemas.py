from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .domain.reproducao import normalizar_tipo


class Base(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ------------------------------------------------------------------ animais e manejos
class AnimalIn(Base):
    numero_brinco: str = Field(min_length=1, max_length=40)
    nome: str | None = Field(default=None, max_length=80)
    raca: str = Field(min_length=1, max_length=40)
    categoria: str = Field(min_length=1, max_length=40)
    numero_lactacoes: int = Field(default=0, ge=0, le=30)
    data_nascimento: date | None = None
    observacao: str | None = Field(default=None, max_length=255)
    ativo: bool = True

    @field_validator("numero_brinco")
    @classmethod
    def _brinco(cls, v: str) -> str:
        v = v.strip()
        if not v or "/" in v:
            raise ValueError("Brinco inválido (não pode ser vazio nem conter '/').")
        return v


class AnimalUpdate(Base):
    nome: str | None = None
    raca: str | None = None
    categoria: str | None = None
    numero_lactacoes: int | None = Field(default=None, ge=0, le=30)
    data_nascimento: date | None = None
    observacao: str | None = None
    ativo: bool | None = None


class SituacaoOut(Base):
    em_lactacao: bool
    dias_em_lactacao: int | None = None
    inicio_lactacao: date | None = None
    ultima_secagem: date | None = None
    gestante: bool = False
    dias_gestacao: int | None = None
    inseminacao: date | None = None
    parto_previsto: date | None = None
    secagem_prevista: date | None = None
    parto_vencido: bool = False


class AnimalOut(AnimalIn):
    foto: str | None = None
    situacao: SituacaoOut | None = None


class ManejoIn(Base):
    tipo_manejo: str
    data_manejo: date
    observacao: str | None = Field(default=None, max_length=255)

    @field_validator("tipo_manejo")
    @classmethod
    def _tipo(cls, v: str) -> str:
        return normalizar_tipo(v)


class ManejoOut(Base):
    id_manejo: int
    numero_brinco: str
    tipo_manejo: str
    data_manejo: date
    observacao: str | None = None


# ------------------------------------------------------------------------- produção
class ProducaoIn(Base):
    data_inicio: date
    data_fim: date
    volume_leite: float = Field(gt=0, le=100000)
    vacas_lactacao: int = Field(ge=0, le=500)
    vacas_entrega: int | None = Field(default=None, ge=0, le=500)
    recem_paridas: int | None = Field(default=None, ge=0, le=500)
    alimentacao: str | None = Field(default=None, max_length=255)
    origem_vacas: Literal["registrada", "reconstituida"] = "registrada"
    vacas_holandesas: int | None = Field(default=None, ge=0)
    vacas_jersey: int | None = Field(default=None, ge=0)
    novilhas_primeira_cria: int | None = Field(default=None, ge=0)
    chuva_observada: bool | None = None
    chuva_detalhe: str | None = Field(default=None, max_length=80)
    # agregados que viram registros em `evento`
    descartando: int = Field(default=0, ge=0)
    motivo_descarte: str | None = Field(default=None, max_length=255)
    casos_doenca: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _datas(self):
        if self.data_fim < self.data_inicio:
            raise ValueError("A data final não pode ser anterior à data inicial.")
        if (self.data_fim - self.data_inicio).days > 14:
            raise ValueError("Um período de produção não pode passar de 15 dias.")
        if self.vacas_entrega is not None and self.vacas_entrega > self.vacas_lactacao:
            raise ValueError("Vacas entregando não pode ser maior que vacas em lactação.")
        return self


class ProducaoOut(ProducaoIn):
    id_producao: int
    litros_por_dia: float
    litros_por_vaca_dia: float | None = None
    temp_dia1: float | None = None
    temp_dia2: float | None = None
    chuva_mm: float | None = None


class SugestaoOut(Base):
    vacas_lactacao: int
    recem_paridas: int
    descartando: int
    motivo_descarte: str | None
    casos_doenca: int
    vacas_entrega: int
    vacas_holandesas: int
    vacas_jersey: int
    novilhas_primeira_cria: int
    temp_dia1: float | None
    temp_dia2: float | None
    chuva_mm: float | None
    clima_disponivel: bool
    alimentacao: str | None
    proximo_inicio: date | None = None
    proximo_fim: date | None = None


# ------------------------------------------------------------------------ previsão
class PrevisaoPedido(Base):
    horizonte_dias: int = Field(ge=1, le=60)
    preco_litro: float = Field(gt=0, le=100)


class PontoSerie(Base):
    data: date
    litros: float
    vacas: int


class PrevisaoOut(Base):
    id_previsao: int | None = None
    id_producao_origem: int
    origem: date
    data_geracao: datetime | None = None
    horizonte_dias: int
    modelo: str
    media_diaria_prevista: float
    volume_previsto: float
    faixa_minima: float
    faixa_maxima: float
    faixa_base: str | None = None
    preco_litro: float
    receita_estimada: float
    receita_minima: float
    receita_maxima: float
    vacas_lactacao_media_projetada: float | None = None
    litros_por_vaca_dia: float | None = None
    serie: list[PontoSerie] = []
    clima_usado: int = 0
