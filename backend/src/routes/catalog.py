from fastapi import APIRouter, Depends

from src.schemas.workflow import CatalogQuery, ClaimForm, RegisterForm
from src.services import catalog
from src.services.security import current_user, operator

router = APIRouter(prefix='/catalog', tags=['catalog'])


@router.get('/claims')
def list_claims(_=Depends(current_user)):
    return catalog.list_claims()


@router.post('/claims', status_code=201)
def allocate(form: ClaimForm, actor=Depends(operator)):
    claim, reused = catalog.create_claim(
        form.start_no, form.end_no, form.quantity, form.request_key, actor)
    return {'claim': claim, 'reused': reused}


@router.get('/claims/{claim_id}')
def get_claim(claim_id: int, _=Depends(current_user)):
    return catalog.get_claim(claim_id)


@router.post('/claims/{claim_id}/register')
def register(claim_id: int, form: RegisterForm, actor=Depends(operator)):
    return catalog.register_claim(claim_id, [row.model_dump() for row in form.scores], actor)


@router.get('/scores')
def search(form: CatalogQuery = Depends(), _=Depends(current_user)):
    return catalog.search_catalog(form.start_no, form.end_no)


@router.get('/request-key')
def request_key(_=Depends(operator)):
    return {'request_key': catalog.new_request_key()}
