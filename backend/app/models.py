"""Modelo de dados, seguindo o DER da Figura 5 do projeto.

Acréscimos em relação ao DER (todos opcionais/nulos, para não quebrar o desenho original):
  - animal.observacao, animal.ativo
  - producao.origem_vacas, vacas_holandesas, vacas_jersey, novilhas_primeira_cria,
    chuva_observada, chuva_detalhe
  - evento.quantidade (descartes e doenças são registrados de forma agregada na planilha)
  - dado_climatico.temperatura_min/max, data_emissao nula para dados observados
  - previsao.modelo, vacas_lactacao_media_projetada
"""
from datetime import date, datetime

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric,
                        String, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _num(p, s):
    return Numeric(p, s, asdecimal=False)


class Animal(Base):
    __tablename__ = "animal"

    numero_brinco: Mapped[str] = mapped_column(String(40), primary_key=True)
    nome: Mapped[str | None] = mapped_column(String(80))
    foto: Mapped[str | None] = mapped_column(String(255))
    raca: Mapped[str] = mapped_column(String(40))
    categoria: Mapped[str] = mapped_column(String(40))
    numero_lactacoes: Mapped[int] = mapped_column(Integer, default=0)
    data_nascimento: Mapped[date | None] = mapped_column(Date)
    observacao: Mapped[str | None] = mapped_column(String(255))
    ativo: Mapped[bool] = mapped_column(Boolean, default=True)

    manejos: Mapped[list["ManejoReprodutivo"]] = relationship(
        back_populates="animal", cascade="all, delete-orphan",
        order_by="ManejoReprodutivo.data_manejo.desc()")
    eventos: Mapped[list["Evento"]] = relationship(back_populates="animal", cascade="all, delete-orphan")


class ManejoReprodutivo(Base):
    __tablename__ = "manejo_reprodutivo"

    id_manejo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    numero_brinco: Mapped[str] = mapped_column(ForeignKey("animal.numero_brinco", ondelete="CASCADE"), index=True)
    tipo_manejo: Mapped[str] = mapped_column(String(40))
    data_manejo: Mapped[date] = mapped_column(Date)
    observacao: Mapped[str | None] = mapped_column(String(255))

    animal: Mapped[Animal] = relationship(back_populates="manejos")


class Producao(Base):
    __tablename__ = "producao"
    __table_args__ = (UniqueConstraint("data_inicio", name="uq_producao_data_inicio"),)

    id_producao: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    data_inicio: Mapped[date] = mapped_column(Date, index=True)
    data_fim: Mapped[date] = mapped_column(Date)
    volume_leite: Mapped[float] = mapped_column(_num(10, 2))
    vacas_lactacao: Mapped[int] = mapped_column(Integer)
    vacas_entrega: Mapped[int | None] = mapped_column(Integer)
    recem_paridas: Mapped[int | None] = mapped_column(Integer)
    alimentacao: Mapped[str | None] = mapped_column(String(255))
    # 'registrada' = informada pelo produtor na época; 'reconstituida' = recalculada depois a partir dos manejos
    origem_vacas: Mapped[str] = mapped_column(String(20), default="registrada")
    vacas_holandesas: Mapped[int | None] = mapped_column(Integer)
    vacas_jersey: Mapped[int | None] = mapped_column(Integer)
    novilhas_primeira_cria: Mapped[int | None] = mapped_column(Integer)
    chuva_observada: Mapped[bool | None] = mapped_column(Boolean)
    chuva_detalhe: Mapped[str | None] = mapped_column(String(80))

    eventos: Mapped[list["Evento"]] = relationship(back_populates="producao", cascade="all, delete-orphan")


class Evento(Base):
    __tablename__ = "evento"

    id_evento: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    numero_brinco: Mapped[str | None] = mapped_column(ForeignKey("animal.numero_brinco", ondelete="CASCADE"), index=True)
    id_producao: Mapped[int | None] = mapped_column(ForeignKey("producao.id_producao", ondelete="CASCADE"), index=True)
    tipo_evento: Mapped[str] = mapped_column(String(30))  # 'descarte', 'mastite', 'doenca', ...
    data_inicio: Mapped[date] = mapped_column(Date)
    data_fim: Mapped[date | None] = mapped_column(Date)
    descricao: Mapped[str | None] = mapped_column(String(255))
    quantidade: Mapped[int] = mapped_column(Integer, default=1)

    animal: Mapped[Animal | None] = relationship(back_populates="eventos")
    producao: Mapped[Producao | None] = relationship(back_populates="eventos")


class DadoClimatico(Base):
    __tablename__ = "dado_climatico"

    id_clima: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    data_referencia: Mapped[date] = mapped_column(Date, index=True)
    # 'observado' | 'previsao' | 'previsao_arquivada' | 'planilha'
    tipo_dado: Mapped[str] = mapped_column(String(20))
    data_emissao: Mapped[datetime | None] = mapped_column(DateTime)
    temperatura_media: Mapped[float | None] = mapped_column(_num(5, 2))
    temperatura_min: Mapped[float | None] = mapped_column(_num(5, 2))
    temperatura_max: Mapped[float | None] = mapped_column(_num(5, 2))
    precipitacao: Mapped[float | None] = mapped_column(_num(7, 2))


class Previsao(Base):
    __tablename__ = "previsao"

    id_previsao: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    id_producao_origem: Mapped[int] = mapped_column(ForeignKey("producao.id_producao", ondelete="CASCADE"), index=True)
    data_geracao: Mapped[datetime] = mapped_column(DateTime)
    horizonte_dias: Mapped[int] = mapped_column(Integer)
    media_diaria_prevista: Mapped[float] = mapped_column(_num(10, 2))
    volume_previsto: Mapped[float] = mapped_column(_num(12, 2))
    faixa_minima: Mapped[float] = mapped_column(_num(12, 2))
    faixa_maxima: Mapped[float] = mapped_column(_num(12, 2))
    preco_litro: Mapped[float] = mapped_column(_num(8, 2))
    receita_estimada: Mapped[float] = mapped_column(_num(12, 2))
    modelo: Mapped[str] = mapped_column(String(60), default="baseline")
    vacas_lactacao_media_projetada: Mapped[float | None] = mapped_column(Float)

    clima: Mapped[list["PrevisaoClima"]] = relationship(cascade="all, delete-orphan")


class PrevisaoClima(Base):
    __tablename__ = "previsao_clima"

    id_previsao: Mapped[int] = mapped_column(ForeignKey("previsao.id_previsao", ondelete="CASCADE"), primary_key=True)
    id_clima: Mapped[int] = mapped_column(ForeignKey("dado_climatico.id_clima", ondelete="CASCADE"), primary_key=True)
