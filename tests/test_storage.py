import importlib
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from io import BytesIO


def test_persistence_and_progress(tmp_path,monkeypatch):
    monkeypatch.setenv('PROFESSEUR_DB',str(tmp_path/'db.sqlite3'))
    from app import storage,main
    monkeypatch.setattr(storage,'DB_PATH',tmp_path/'db.sqlite3')
    client=TestClient(main.app, base_url="http://127.0.0.1")
    out=BytesIO(); pdf=canvas.Canvas(out); pdf.drawString(72,700,'Azure: stockage cloud et machine virtuelle.'); pdf.save()
    response=client.post('/upload',files={'file':('cours.pdf',out.getvalue(),'application/pdf')})
    assert response.status_code==200, response.text
    doc_id=response.json()['id']
    assert any(d['id']==doc_id for d in client.get('/documents').json()['documents'])

    assert main.document_or_404(doc_id)['name']=='cours.pdf'
    assert client.post('/progress',json={'document_id':doc_id,'correct':True}).json()=={'correct':1,'attempts':1}
    assert client.post('/progress',json={'document_id':doc_id,'correct':False}).json()=={'correct':1,'attempts':2}
    assert client.get('/progress/'+doc_id).json()=={'correct':1,'attempts':2}

def test_missing_document(tmp_path,monkeypatch):
    from app import storage,main
    monkeypatch.setattr(storage,'DB_PATH',tmp_path/'empty.sqlite3')
    assert TestClient(main.app, base_url="http://127.0.0.1").get('/progress/absent').status_code==404
