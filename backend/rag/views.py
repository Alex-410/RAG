from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework import status
from django.views.decorators.csrf import csrf_exempt
from django.http import JsonResponse
from django.urls import path
import os
import json
import re
import uuid
import requests
from pathlib import Path
from dotenv import load_dotenv
from reranker import rerank

env_path = Path(__file__).resolve().parent.parent.parent / '.env'
if env_path.exists():
    load_dotenv(env_path)

RAG_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'rag_data')
os.makedirs(RAG_DATA_DIR, exist_ok=True)

FAISS_INDEX_FILE = os.path.join(RAG_DATA_DIR, 'faiss_index')
DOCS_FILE = os.path.join(RAG_DATA_DIR, 'documents.json')
CHAT_HISTORY_FILE = os.path.join(RAG_DATA_DIR, 'chat_history.json')

OLLAMA_BASE_URL = os.getenv('OLLAMA_BASE_URL', 'http://localhost:11434')
EMBEDDING_MODEL = os.getenv('EMBEDDING_MODEL', 'qwen3-embedding:0.6b')
RERANK_MODEL = os.getenv('RERANK_MODEL', 'BAAI/bge-reranker-v2-m3')
LLM_API_KEY = os.getenv('LLM_API_KEY', '')
LLM_MODEL = os.getenv('LLM_MODEL', 'deepseek-chat')
LLM_BASE_URL = os.getenv('LLM_BASE_URL', 'https://api.deepseek.com')

faiss_index = None
documents = []


def get_embeddings(texts):
    url = f'{OLLAMA_BASE_URL}/api/embed'
    vectors = []
    for text in texts:
        try:
            resp = requests.post(url, json={'model': EMBEDDING_MODEL, 'input': text}, timeout=30)
            resp.raise_for_status()
            result = resp.json()
            if 'embedding' in result:
                vectors.append(result['embedding'])
            elif 'embeddings' in result:
                vectors.append(result['embeddings'][0])
            else:
                raise Exception(f'Ollama响应缺少embedding字段: {result}')
        except requests.exceptions.RequestException as e:
            raise Exception(f'连接Ollama失败: {str(e)}')
        except (KeyError, ValueError, IndexError) as e:
            raise Exception(f'Ollama响应格式错误: {str(e)}')
    return vectors


def _sentence_boundary(text, low, high):
    """Find the nearest sentence boundary in text[low:high], preferring the rightmost good break."""
    if low >= high:
        return high
    candidates = []
    for ch in '。！？.!?\n':
        pos = text.rfind(ch, low, high)
        if pos >= low:
            candidates.append(pos + 1)
    if candidates:
        return max(candidates)
    for ch in '；;，,）)》":：':
        pos = text.rfind(ch, low, high)
        if pos >= low:
            return pos + 1
    return high


def chunk_text(text, strategy='fixed', chunk_size=500, overlap=50):
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    text = text.strip()
    if not text:
        return []

    # ── Fixed: character-level with sentence-boundary awareness ──
    if strategy == 'fixed':
        chunks = []
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                search_start = max(start + chunk_size * 3 // 4, start)
                boundary = _sentence_boundary(text, search_start, end)
                if boundary > search_start:
                    end = boundary
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            if overlap <= 0:
                start = end
            else:
                start = start + chunk_size - overlap
            if start >= len(text):
                break
            if start <= 0 and overlap > 0:
                break
        return chunks

    # ── Recursive: paragraph-aware with sentence fallback ──
    elif strategy == 'recursive':
        paragraphs = [p.strip() for p in text.split('\n\n') if p.strip()]
        if not paragraphs:
            return [text]

        chunks = []
        current = ''
        for para in paragraphs:
            if len(current) + len(para) + 2 <= chunk_size:
                current += ('\n\n' if current else '') + para
            else:
                if current:
                    chunks.append(current)
                if len(para) > chunk_size:
                    sub_start = 0
                    while sub_start < len(para):
                        sub_end = min(sub_start + chunk_size, len(para))
                        if sub_end < len(para):
                            s = max(sub_start, sub_end - overlap - 50)
                            b = _sentence_boundary(para, s, sub_end)
                            if b > s:
                                sub_end = b
                        sub = para[sub_start:sub_end].strip()
                        if sub:
                            chunks.append(sub)
                        sub_start = sub_end - overlap
                        if sub_start <= 0:
                            break
                    current = ''
                else:
                    current = para
        if current:
            chunks.append(current)
        return chunks

    # ── Parent: structure-aware (headers → sections → paragraphs) ──
    elif strategy == 'parent':
        lines = text.split('\n')
        sections = []
        heading = ''
        body = []

        def flush_section():
            nonlocal heading, body
            content = '\n'.join(body).strip() if body else ''
            if heading or content:
                sections.append((heading, content))
            heading = ''
            body = []

        for line in lines:
            stripped = line.strip()
            if re.match(r'^#{1,6}\s+\S', stripped) or \
               re.match(r'^(\d+|[IVXLCDM]+)[\.、\)]\s+\S', stripped):
                flush_section()
                heading = stripped
            else:
                body.append(line)
        flush_section()

        if not sections or (len(sections) == 1 and not sections[0][0]):
            paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
            sections = [('', p) for p in paragraphs]

        chunks = []
        buffer = []
        buf_len = 0

        def emit():
            nonlocal buffer, buf_len
            if buffer:
                text_out = '\n\n'.join(buffer)
                if text_out.strip():
                    chunks.append(text_out.strip())
                buffer = []
                buf_len = 0

        for h, body_text in sections:
            seg = (h + '\n' + body_text) if h else body_text
            seg = seg.strip()
            if not seg:
                continue
            if len(seg) > chunk_size:
                emit()
                sub = chunk_text(seg, 'recursive', chunk_size, overlap)
                chunks.extend(sub)
            elif buf_len + len(seg) + 2 <= chunk_size:
                entry = (h + '\n' + body_text) if h else body_text
                buffer.append(entry)
                buf_len += len(entry)
            else:
                emit()
                buffer.append((h + '\n' + body_text) if h else body_text)
                buf_len = len(seg)
        emit()
        return chunks

    return [text]


def extract_text_from_file(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    text = ''

    if ext in ['.txt', '.md']:
        encodings = ['utf-8', 'gbk', 'gb2312', 'gb18030', 'big5']
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    text = f.read()
                break
            except UnicodeDecodeError:
                continue
        if not text:
            return '', '无法解码文件，请确保文件是UTF-8编码'

    elif ext == '.pdf':
        try:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text += page_text + '\n'
        except Exception:
            pass

        if not text.strip():
            try:
                import PyPDF2
                with open(file_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    for page in reader.pages:
                        page_text = page.extract_text()
                        if page_text:
                            text += page_text + '\n'
            except Exception as e:
                return '', str(e)

    elif ext == '.docx':
        try:
            from docx import Document
            doc = Document(file_path)
            for para in doc.paragraphs:
                if para.text.strip():
                    text += para.text + '\n'
        except Exception as e:
            return '', str(e)

    return text, None


@csrf_exempt
@api_view(['POST'])
def upload_document(request):
    if 'file' not in request.FILES:
        return JsonResponse({'error': '请上传文件'}, status=status.HTTP_400_BAD_REQUEST)
    
    file = request.FILES['file']
    if file.name == '':
        return JsonResponse({'error': '请上传文件'}, status=status.HTTP_400_BAD_REQUEST)
    
    ext = os.path.splitext(file.name)[1].lower()

    if ext not in ['.txt', '.md', '.pdf', '.docx']:
        return JsonResponse({'error': '不支持的文件类型，仅支持 TXT/MD/PDF/DOCX'}, status=status.HTTP_400_BAD_REQUEST)

    strategy = request.data.get('strategy', 'fixed')
    chunk_size = int(request.data.get('chunk_size', 500))
    overlap = int(request.data.get('overlap', 50))
    second_strategy = request.data.get('second_strategy', '').strip()
    second_chunk_size = request.data.get('second_chunk_size', '').strip()
    second_overlap = int(request.data.get('second_overlap', 0))

    filename = file.name
    temp_filename = f"{uuid.uuid4().hex}{ext}"
    temp_path = os.path.join(RAG_DATA_DIR, temp_filename)

    with open(temp_path, 'wb') as f:
        for chunk in file.chunks():
            f.write(chunk)
    
    text, error = extract_text_from_file(temp_path)
    if error:
        os.remove(temp_path)
        return JsonResponse({'error': f'解析文件失败: {error}'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    os.remove(temp_path)
    
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    text = text.strip()

    if not text:
        return JsonResponse({'error': '无法从文件中提取到文本内容（PDF/DOCX 可能是扫描件、图片格式或加密文件）'}, status=status.HTTP_400_BAD_REQUEST)

    chunks = chunk_text(text, strategy, chunk_size, overlap)

    # Second-level chunking
    if second_strategy and second_chunk_size:
        second_chunk_size = int(second_chunk_size)
        refined = []
        for ch in chunks:
            sub = chunk_text(ch, second_strategy, second_chunk_size, second_overlap)
            refined.extend(sub)
        chunks = [c for c in refined if c.strip()]

    preview_chunks = [{'index': i, 'content': chunk, 'selected': True} for i, chunk in enumerate(chunks)]

    return JsonResponse({
        'preview': True,
        'filename': filename,
        'chunks': preview_chunks,
        'strategy': strategy
    })


@csrf_exempt
@api_view(['POST'])
def save_chunks(request):
    data = request.data
    filename = data.get('filename', '')
    strategy = data.get('strategy', 'fixed')
    selected_chunks = data.get('selected_chunks', [])
    
    if not selected_chunks:
        return JsonResponse({'error': '请至少选择一个切片'}, status=status.HTTP_400_BAD_REQUEST)
    
    global faiss_index, documents
    
    try:
        vectors = get_embeddings(selected_chunks)
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    
    import numpy as np
    vectors = np.array(vectors).astype('float32')
    
    if faiss_index is None:
        import faiss
        dim = vectors.shape[1]
        faiss_index = faiss.IndexFlatL2(dim)
    
    faiss_index.add(vectors)
    
    doc_id = len(documents)
    for i, chunk in enumerate(selected_chunks):
        documents.append({
            'id': f'{doc_id}_{i}',
            'filename': filename,
            'chunk_index': i,
            'content': chunk,
            'strategy': strategy
        })
    
    import faiss
    faiss.write_index(faiss_index, FAISS_INDEX_FILE + '.index')
    with open(DOCS_FILE, 'w', encoding='utf-8') as f:
        json.dump(documents, f, ensure_ascii=False, indent=2)
    
    return JsonResponse({
        'success': True,
        'filename': filename,
        'chunks': len(selected_chunks),
        'strategy': strategy
    })


@api_view(['GET'])
def get_status(request):
    global faiss_index, documents
    if faiss_index is None or len(documents) == 0:
        load_faiss_index()
    
    docs_list = []
    if documents:
        file_names = set(d['filename'] for d in documents)
        for fname in file_names:
            count = sum(1 for d in documents if d['filename'] == fname)
            docs_list.append({'filename': fname, 'count': count})
    
    return JsonResponse({
        'has_index': faiss_index is not None,
        'doc_count': len(documents),
        'docs': docs_list,
        'embedding_model': EMBEDDING_MODEL,
        'rerank_model': RERANK_MODEL
    })


@api_view(['POST'])
def delete_document(request):
    global faiss_index, documents
    filename = request.data.get('filename', '')
    
    if not filename:
        return JsonResponse({'error': '请指定要删除的文件'}, status=status.HTTP_400_BAD_REQUEST)
    
    if faiss_index is None or len(documents) == 0:
        load_faiss_index()
    
    if faiss_index is None:
        return JsonResponse({'error': '知识库为空'}, status=status.HTTP_400_BAD_REQUEST)
    
    import numpy as np
    
    indices_to_keep = [i for i, d in enumerate(documents) if d['filename'] != filename]
    
    if len(indices_to_keep) == len(documents):
        return JsonResponse({'error': '文件不存在'}, status=status.HTTP_400_BAD_REQUEST)
    
    if len(indices_to_keep) == 0:
        faiss_index = None
        documents = []
        if os.path.exists(FAISS_INDEX_FILE + '.index'):
            os.remove(FAISS_INDEX_FILE + '.index')
        if os.path.exists(DOCS_FILE):
            os.remove(DOCS_FILE)
    else:
        import faiss
        dim = faiss_index.d
        new_index = faiss.IndexFlatL2(dim)
        
        new_docs = []
        for i in indices_to_keep:
            new_docs.append(documents[i])
            vec = faiss_index.reconstruct(i)
            new_index.add(vec.reshape(1, -1))
        
        faiss_index = new_index
        documents = new_docs
        
        faiss.write_index(faiss_index, FAISS_INDEX_FILE + '.index')
        with open(DOCS_FILE, 'w', encoding='utf-8') as f:
            json.dump(documents, f, ensure_ascii=False, indent=2)
    
    return JsonResponse({'success': True})


def load_faiss_index():
    global faiss_index, documents
    if os.path.exists(FAISS_INDEX_FILE + '.index'):
        import faiss
        faiss_index = faiss.read_index(FAISS_INDEX_FILE + '.index')
    if os.path.exists(DOCS_FILE):
        with open(DOCS_FILE, 'r', encoding='utf-8') as f:
            documents = json.load(f)
    return faiss_index, documents


@csrf_exempt
@api_view(['POST'])
def chat(request):
    data = request.data
    question = data.get('question', '').strip()
    if not question:
        return JsonResponse({'error': '请输入问题'}, status=status.HTTP_400_BAD_REQUEST)
    
    use_rerank = data.get('use_rerank', False)
    
    history = []
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, 'r', encoding='utf-8') as f:
            history = json.load(f)
    
    global faiss_index, documents
    load_faiss_index()

    if faiss_index is None or len(documents) == 0:
        return JsonResponse({'error': '请先上传文档'}, status=status.HTTP_400_BAD_REQUEST)

    # Query expansion: improve retrieval for common question patterns
    # Multi-query retrieval: generate multiple search queries for better coverage
    search_queries = [question]
    if any(w in question for w in ['主角', '主人公']):
        search_queries.append(f'{question} 主要人物 我是谁 故事主角')
        search_queries.append('故事背景 主角身份 人物介绍 穿越 身份来历')
    elif any(w in question for w in ['情节', '故事', '剧情', '讲了', '内容']):
        search_queries.append('故事 情节 经过 事件 发生了什么 主线')

    all_vectors = get_embeddings(search_queries)
    import numpy as np
    all_vectors = np.array(all_vectors).astype('float32')

    top_k = 30
    seen_indices = set()
    retrieved_chunks = []
    for vec in all_vectors:
        distances, indices = faiss_index.search(vec.reshape(1, -1), min(top_k, len(documents)))
        for i, idx in enumerate(indices[0]):
            idx = int(idx)
            if idx >= 0 and idx < len(documents) and idx not in seen_indices:
                seen_indices.add(idx)
                retrieved_chunks.append({
                    'content': documents[idx]['content'],
                    'filename': documents[idx]['filename'],
                    'score': float(distances[0][i]),
                    'index': idx
                })

    # Sort by relevance score
    retrieved_chunks.sort(key=lambda x: x['score'])
    
    if use_rerank and RERANK_MODEL:
        chunk_texts = [c['content'] for c in retrieved_chunks]
        rerank_results = rerank(question, chunk_texts, top_k=5)
        reranked = []
        for idx, rscore in rerank_results:
            idx = int(idx)
            if idx < len(retrieved_chunks):
                chunk = dict(retrieved_chunks[idx])
                chunk['rerank_score'] = float(rscore)
                reranked.append(chunk)
        retrieved_chunks = reranked
    
    context = '\n\n'.join([f'[{c["filename"]}]\n{c["content"]}' for c in retrieved_chunks])
    
    prompt = f'''请基于以下知识库片段回答问题。这些片段来自同一份文档的不同位置。

要求：
- 仔细阅读所有片段，将不同片段中相关的信息进行关联和综合
- 如果某个信息在多个片段中互相印证，那就是可靠的
- 只有在所有片段都完全没有相关信息时，才说明"未找到相关信息"

知识库片段：
{context}

问题：{question}

回答：'''

    try:
        llm_url = f'{LLM_BASE_URL}/v1/chat/completions'
        
        payload = {
            'model': LLM_MODEL,
            'messages': [
                {'role': 'system', 'content': '你是一个专业的RAG问答助手。根据提供的知识库片段回答问题。核心要求：仔细关联和综合不同片段中的信息，不要因为信息分散就说"无法确定"，而应整合后给出答案。除非所有片段都完全没有相关信息，否则不要轻易说"不知道"。回答要简洁准确。'},
                {'role': 'user', 'content': prompt}
            ],
            'temperature': 0.3,
            'top_p': 0.85
        }
        
        resp = requests.post(llm_url, json=payload, headers={
            'Authorization': f'Bearer {LLM_API_KEY}',
            'Content-Type': 'application/json'
        }, timeout=60)
        
        resp.raise_for_status()
        result = resp.json()
        answer = result['choices'][0]['message']['content']
        
    except requests.exceptions.RequestException as e:
        answer = f'调用LLM失败: 网络错误 - {str(e)}'
    except (KeyError, IndexError) as e:
        answer = f'调用LLM失败: 响应格式错误 - {str(e)}'
    except Exception as e:
        answer = f'调用LLM失败: {str(e)}'
    
    history.append({'role': 'user', 'content': question})
    history.append({'role': 'assistant', 'content': answer})
    
    with open(CHAT_HISTORY_FILE, 'w', encoding='utf-8') as f:
        json.dump(history, f, ensure_ascii=False, indent=2)
    
    return JsonResponse({
        'answer': answer,
        'retrieved_chunks': retrieved_chunks[:5],
        'history': history,
        'use_rerank': use_rerank and bool(RERANK_MODEL)
    })


@api_view(['GET'])
def get_history(request):
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, 'r', encoding='utf-8') as f:
            history = json.load(f)
    else:
        history = []
    return JsonResponse({'history': history})


@api_view(['POST'])
def clear_history(request):
    if os.path.exists(CHAT_HISTORY_FILE):
        os.remove(CHAT_HISTORY_FILE)
    return JsonResponse({'success': True})


urlpatterns = [
    path('upload/', upload_document, name='rag-upload'),
    path('save/', save_chunks, name='rag-save'),
    path('status/', get_status, name='rag-status'),
    path('delete/', delete_document, name='rag-delete'),
    path('chat/', chat, name='rag-chat'),
    path('history/', get_history, name='rag-history'),
    path('clear/', clear_history, name='rag-clear'),
]
