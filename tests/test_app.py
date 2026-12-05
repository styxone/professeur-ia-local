from fastapi.testclient import TestClient
from app.main import app, document_or_404
from reportlab.pdfgen import canvas
import io
client=TestClient(app, base_url="http://127.0.0.1")

def make_pdf():
    b=io.BytesIO(); c=canvas.Canvas(b); c.drawString(50,750,'Azure est une plateforme cloud.'); c.save(); return b.getvalue()

def test_health():
    assert client.get('/health').json()['status']=='ok'

def test_reject_non_pdf():
    assert client.post('/upload',files={'file':('bad.txt',b'hello','text/plain')}).status_code==400

def test_pdf_and_unknown_document():
    r=client.post('/upload',files={'file':('course.pdf',make_pdf(),'application/pdf')})
    assert r.status_code==200, r.text
    assert 'Azure' in document_or_404(r.json()['id'])['chunks'][0]['text']
    assert client.post('/ask',json={'document_id':'missing','question':'Bonjour'}).status_code==404

def test_empty_pdf():
    assert client.post('/upload',files={'file':('bad.pdf',b'not a pdf','application/pdf')}).status_code==400

from unittest.mock import patch
from app.main import retrieve, split_pages

def test_retrieval_prioritizes_relevant_page():
    chunks=split_pages(['La photosynthèse utilise la lumière.', 'Azure utilise des machines virtuelles et des réseaux.'])
    found=retrieve(chunks,'Comment fonctionnent les machines virtuelles Azure ?')
    assert found[0]['page']==2

def test_ask_with_mocked_ollama_and_page_sources():
    r=client.post('/upload',files={'file':('cours.pdf',make_pdf(),'application/pdf')})
    doc_id=r.json()['id']
    with patch('app.main.generate',return_value='Azure est un cloud [Page 1].') as mock:
        answer=client.post('/ask',json={'document_id':doc_id,'question':'Explique Azure'})
    assert answer.status_code==200
    assert answer.json()['sources']==[1]
    assert mock.called

def test_no_match_does_not_call_ollama():
    r=client.post('/upload',files={'file':('cours.pdf',make_pdf(),'application/pdf')})
    with patch('app.main.generate') as mock:
        answer=client.post('/ask',json={'document_id':r.json()['id'],'question':'photosynthèse'})
    assert answer.json()['sources']==[]
    mock.assert_not_called()

def test_quiz_rejects_out_of_range_count():
    response = client.post('/upload', files={'file': ('cours.pdf', make_pdf(), 'application/pdf')})
    assert client.post('/quiz', json={'document_id': response.json()['id'], 'count': 16}).status_code == 422

def test_transcribe_rejects_wrong_format():
    r=client.post('/transcribe',files={'file':('x.txt',b'hello','text/plain')})
    assert r.status_code==400

def test_transcribe_rejects_empty_audio():
    r=client.post('/transcribe',files={'file':('x.wav',b'','audio/wav')})
    assert r.status_code==400

def test_transcribe_missing_dependency_or_invalid_audio():
    import builtins
    real_import=builtins.__import__
    def fake_import(name,*args,**kwargs):
        if name=='faster_whisper': raise ImportError('not installed')
        return real_import(name,*args,**kwargs)
    with patch('builtins.__import__',side_effect=fake_import):
        r=client.post('/transcribe',files={'file':('x.wav',b'not audio','audio/wav')})
    assert r.status_code==503

def test_voice_controls_in_homepage():
    html=client.get('/').text
    assert 'id="mic"' in html and 'id="repeat"' in html
