import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import hoje, settings
from ..database import get_db
from ..domain import reproducao as rep
from ..models import Animal, ManejoReprodutivo
from ..schemas import AnimalIn, AnimalOut, AnimalUpdate, ManejoIn, ManejoOut, SituacaoOut
from ..services.rebanho import PARAMS

router = APIRouter(tags=["animais"])


def situacao_out(a: Animal, ref=None) -> SituacaoOut:
    ref = ref or hoje()
    s = rep.situacao([rep.Manejo(m.data_manejo, m.tipo_manejo) for m in a.manejos], ref, PARAMS)
    pr = s.prenhez
    return SituacaoOut(
        em_lactacao=s.em_lactacao, dias_em_lactacao=s.dias_em_lactacao, inicio_lactacao=s.inicio_lactacao,
        ultima_secagem=s.ultima_secagem, gestante=pr is not None,
        dias_gestacao=pr.dias_gestacao if pr else None, inseminacao=pr.inseminacao if pr else None,
        parto_previsto=pr.parto_previsto if pr else None, secagem_prevista=pr.secagem_prevista if pr else None,
        parto_vencido=bool(pr and pr.vencida))


def animal_out(a: Animal) -> AnimalOut:
    out = AnimalOut.model_validate(a)
    out.situacao = situacao_out(a)
    return out


def _get(db: Session, brinco: str) -> Animal:
    a = db.get(Animal, brinco)
    if a is None:
        raise HTTPException(404, f"Animal {brinco!r} não encontrado.")
    return a


@router.get("/animais", response_model=list[AnimalOut])
def listar(incluir_inativos: bool = False, db: Session = Depends(get_db)):
    q = select(Animal).options(selectinload(Animal.manejos)).order_by(Animal.numero_brinco)
    if not incluir_inativos:
        q = q.where(Animal.ativo.is_(True))
    return [animal_out(a) for a in db.execute(q).scalars()]


@router.post("/animais", response_model=AnimalOut, status_code=201)
def criar(dados: AnimalIn, db: Session = Depends(get_db)):
    if db.get(Animal, dados.numero_brinco):
        raise HTTPException(409, f"Já existe um animal com o brinco {dados.numero_brinco!r}.")
    a = Animal(**dados.model_dump())
    db.add(a)
    db.commit()
    return animal_out(a)


@router.get("/animais/{brinco}", response_model=AnimalOut)
def detalhar(brinco: str, db: Session = Depends(get_db)):
    return animal_out(_get(db, brinco))


@router.put("/animais/{brinco}", response_model=AnimalOut)
def atualizar(brinco: str, dados: AnimalUpdate, db: Session = Depends(get_db)):
    a = _get(db, brinco)
    for campo, valor in dados.model_dump(exclude_unset=True).items():
        if campo in ("raca", "categoria", "ativo") and valor is None:
            continue
        setattr(a, campo, valor)
    db.commit()
    return animal_out(a)


@router.delete("/animais/{brinco}", status_code=204)
def excluir(brinco: str, db: Session = Depends(get_db)):
    db.delete(_get(db, brinco))
    db.commit()


@router.post("/animais/{brinco}/foto", response_model=AnimalOut)
def enviar_foto(brinco: str, arquivo: UploadFile = File(...), db: Session = Depends(get_db)):
    a = _get(db, brinco)
    if not (arquivo.content_type or "").startswith("image/"):
        raise HTTPException(415, "Envie um arquivo de imagem.")
    conteudo = arquivo.file.read(5 * 1024 * 1024 + 1)
    if len(conteudo) > 5 * 1024 * 1024:
        raise HTTPException(413, "A foto passa de 5 MB.")
    pasta = Path(settings.fotos_dir)
    pasta.mkdir(parents=True, exist_ok=True)
    ext = {"image/png": ".png", "image/webp": ".webp"}.get(arquivo.content_type, ".jpg")
    nome = f"{uuid.uuid4().hex}{ext}"
    (pasta / nome).write_bytes(conteudo)
    if a.foto:
        (pasta / Path(a.foto).name).unlink(missing_ok=True)
    a.foto = f"/fotos/{nome}"
    db.commit()
    return animal_out(a)


# ------------------------------------------------------------------------- manejos
@router.get("/animais/{brinco}/manejos", response_model=list[ManejoOut])
def listar_manejos(brinco: str, db: Session = Depends(get_db)):
    return _get(db, brinco).manejos


@router.post("/animais/{brinco}/manejos", response_model=ManejoOut, status_code=201)
def criar_manejo(brinco: str, dados: ManejoIn, db: Session = Depends(get_db)):
    a = _get(db, brinco)
    if any(m.data_manejo == dados.data_manejo and m.tipo_manejo == dados.tipo_manejo for m in a.manejos):
        raise HTTPException(409, "Esse manejo já está registrado nessa data.")
    m = ManejoReprodutivo(numero_brinco=brinco, **dados.model_dump())
    db.add(m)
    db.commit()
    return m


@router.put("/manejos/{id_manejo}", response_model=ManejoOut)
def atualizar_manejo(id_manejo: int, dados: ManejoIn, db: Session = Depends(get_db)):
    m = db.get(ManejoReprodutivo, id_manejo)
    if m is None:
        raise HTTPException(404, "Manejo não encontrado.")
    for k, v in dados.model_dump().items():
        setattr(m, k, v)
    db.commit()
    return m


@router.delete("/manejos/{id_manejo}", status_code=204)
def excluir_manejo(id_manejo: int, db: Session = Depends(get_db)):
    m = db.get(ManejoReprodutivo, id_manejo)
    if m is None:
        raise HTTPException(404, "Manejo não encontrado.")
    db.delete(m)
    db.commit()
