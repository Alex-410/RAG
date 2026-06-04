from flask import Flask, request, jsonify
from flask_cors import CORS
import os
import json
import re
import requests
from pathlib import Path
import uuid
from reranker import rerank

app = Flask(__name__)
CORS(app)

env_path = Path(__file__).resolve().parent.parent / '.env'
if env_path.exists():
    from dotenv import load_dotenv
    load_dotenv(env_path)

RAG_DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'rag_data')
os.makedirs(RAG_DATA_DIR, exist_ok=True)

FAISS_INDEX_FILE = os.path.join(RAG_DATA_DIR, 'faiss_index')
DOCS_FILE = os.path.join(RAG_DATA_DIR, 'documents.json')
CHAT_HISTORY_FILE = os.path.join(RAG_DATA_DIR, 'chat_history.json')
CONVERSATIONS_FILE = os.path.join(RAG_DATA_DIR, 'conversations.json')
DOC_META_FILE = os.path.join(RAG_DATA_DIR, 'doc_meta.json')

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
    # fallback: punctuation boundary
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
                    # break the oversized paragraph at sentence boundaries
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
        # 1. Detect markdown headers, numbered sections, or paragraph clusters
        lines = text.split('\n')
        sections = []  # list of (heading, body_lines)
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
            # Detect markdown header (# ##), numbered (1. 1、), roman numeral
            if re.match(r'^#{1,6}\s+\S', stripped) or \
               re.match(r'^(\d+|[IVXLCDM]+)[\.、\)]\s+\S', stripped):
                flush_section()
                heading = stripped
            else:
                body.append(line)
        flush_section()

        # 2. If no structure found, fall back to paragraph-based
        if not sections or (len(sections) == 1 and not sections[0][0]):
            paragraphs = [p.strip() for p in re.split(r'\n\s*\n', text) if p.strip()]
            sections = [('', p) for p in paragraphs]

        # 3. Group into chunks respecting chunk_size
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
                # oversized section → emit buffer first, then split recursively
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
        # Try pdfplumber first (better CJK support), fallback to PyPDF2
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


@app.route('/api/rag/upload/', methods=['POST'])
def upload_document():
    if 'file' not in request.files:
        return jsonify({'error': '请上传文件'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': '请上传文件'}), 400
    
    ext = os.path.splitext(file.filename)[1].lower()

    if ext not in ['.txt', '.md', '.pdf', '.docx']:
        return jsonify({'error': '不支持的文件类型，仅支持 TXT/MD/PDF/DOCX'}), 400

    strategy = request.form.get('strategy', 'fixed')
    chunk_size = int(request.form.get('chunk_size', 500))
    overlap = int(request.form.get('overlap', 50))
    second_strategy = request.form.get('second_strategy', '').strip()
    second_chunk_size = request.form.get('second_chunk_size', '').strip()
    second_overlap = int(request.form.get('second_overlap', 0))

    filename = file.filename
    temp_filename = f"{uuid.uuid4().hex}{ext}"
    temp_path = os.path.join(RAG_DATA_DIR, temp_filename)
    file.save(temp_path)

    text, error = extract_text_from_file(temp_path)
    if error:
        os.remove(temp_path)
        return jsonify({'error': f'解析文件失败: {error}'}), 500

    os.remove(temp_path)

    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    text = text.strip()

    if not text:
        return jsonify({'error': '无法从文件中提取到文本内容（PDF/DOCX 可能是扫描件、图片格式或加密文件）'}), 400

    chunks = chunk_text(text, strategy, chunk_size, overlap)

    # Second-level chunking: further split each first-level chunk
    if second_strategy and second_chunk_size:
        second_chunk_size = int(second_chunk_size)
        refined = []
        for ch in chunks:
            sub = chunk_text(ch, second_strategy, second_chunk_size, second_overlap)
            refined.extend(sub)
        chunks = [c for c in refined if c.strip()]

    preview_chunks = [{'index': i, 'content': chunk, 'selected': True} for i, chunk in enumerate(chunks)]

    return jsonify({
        'preview': True,
        'filename': filename,
        'chunks': preview_chunks,
        'strategy': strategy
    })


@app.route('/api/rag/save/', methods=['POST'])
def save_chunks():
    data = request.get_json()
    filename = data.get('filename', '')
    strategy = data.get('strategy', 'fixed')
    selected_chunks = data.get('selected_chunks', [])
    
    if not selected_chunks:
        return jsonify({'error': '请至少选择一个切片'}), 400
    
    global faiss_index, documents
    
    try:
        vectors = get_embeddings(selected_chunks)
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    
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
    
    return jsonify({
        'success': True,
        'filename': filename,
        'chunks': len(selected_chunks),
        'strategy': strategy
    })


@app.route('/api/rag/status/', methods=['GET'])
def get_status():
    global faiss_index, documents
    if faiss_index is None or len(documents) == 0:
        load_faiss_index()
    
    docs_list = []
    if documents:
        file_names = set(d['filename'] for d in documents)
        for fname in file_names:
            count = sum(1 for d in documents if d['filename'] == fname)
            docs_list.append({'filename': fname, 'count': count})
    
    return jsonify({
        'has_index': faiss_index is not None,
        'doc_count': len(documents),
        'docs': docs_list,
        'embedding_model': EMBEDDING_MODEL,
        'rerank_model': RERANK_MODEL
    })


@app.route('/api/rag/delete/', methods=['POST'])
def delete_document():
    global faiss_index, documents
    data = request.get_json()
    filename = data.get('filename', '')
    
    if not filename:
        return jsonify({'error': '请指定要删除的文件'}), 400
    
    if faiss_index is None or len(documents) == 0:
        load_faiss_index()
    
    if faiss_index is None:
        return jsonify({'error': '知识库为空'}), 400
    
    import numpy as np
    
    indices_to_keep = [i for i, d in enumerate(documents) if d['filename'] != filename]
    
    if len(indices_to_keep) == len(documents):
        return jsonify({'error': '文件不存在'}), 400
    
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
    
    return jsonify({'success': True})


def load_faiss_index():
    global faiss_index, documents
    if os.path.exists(FAISS_INDEX_FILE + '.index'):
        import faiss
        faiss_index = faiss.read_index(FAISS_INDEX_FILE + '.index')
    if os.path.exists(DOCS_FILE):
        with open(DOCS_FILE, 'r', encoding='utf-8') as f:
            documents = json.load(f)
    return faiss_index, documents


def load_conversations():
    if not os.path.exists(CONVERSATIONS_FILE):
        migrate_old_history()
    if os.path.exists(CONVERSATIONS_FILE):
        with open(CONVERSATIONS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return []


def save_conversations(conversations):
    with open(CONVERSATIONS_FILE, 'w', encoding='utf-8') as f:
        json.dump(conversations, f, ensure_ascii=False, indent=2)


def migrate_old_history():
    if os.path.exists(CHAT_HISTORY_FILE):
        with open(CHAT_HISTORY_FILE, 'r', encoding='utf-8') as f:
            old = json.load(f)
        if old:
            save_conversations([{
                'id': uuid.uuid4().hex[:8],
                'title': '历史对话',
                'messages': old
            }])
            os.remove(CHAT_HISTORY_FILE)


@app.route('/api/rag/chat/', methods=['POST'])
def chat():
    data = request.get_json()
    question = data.get('question', '').strip()
    if not question:
        return jsonify({'error': '请输入问题'}), 400

    use_rerank = data.get('use_rerank', False)
    selected_docs = data.get('selected_docs', [])
    conversation_id = data.get('conversation_id', '')

    conversations = load_conversations()
    conv = None
    for c in conversations:
        if c['id'] == conversation_id:
            conv = c
            break
    if conv is None:
        conv = {
            'id': conversation_id or uuid.uuid4().hex[:8],
            'title': '新对话',
            'messages': []
        }
        conversations.append(conv)

    history = conv['messages']

    global faiss_index, documents
    load_faiss_index()

    if faiss_index is None or len(documents) == 0:
        return jsonify({'error': '请先上传文档'}), 400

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
    
    retrieved_chunks = []
    for i, idx in enumerate(indices[0]):
        idx = int(idx)
        if idx >= 0 and idx < len(documents):
            retrieved_chunks.append({
                'content': documents[idx]['content'],
                'filename': documents[idx]['filename'],
                'score': float(distances[0][i]),
                'index': idx
            })
    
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

    # Filter by selected docs per conversation
    if selected_docs:
        retrieved_chunks = [c for c in retrieved_chunks if c['filename'] in selected_docs]
        if not retrieved_chunks:
            # If no results after filtering, try without filter
            pass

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
        
        result = resp.json()
        answer = result['choices'][0]['message']['content']
        
    except Exception as e:
        answer = f'调用LLM失败: {str(e)}'
    
    # Save retrieved chunks with messages (limit to 5 for storage)
    saved_retrieved = [{
        'content': c['content'],
        'filename': c['filename'],
        'score': c['score'],
        'rerank_score': c.get('rerank_score')
    } for c in retrieved_chunks[:5]]

    conv['messages'].append({'role': 'user', 'content': question})
    conv['messages'].append({'role': 'assistant', 'content': answer, 'retrieved': saved_retrieved})
    if conv['title'] == '新对话' and len(question) > 0:
        conv['title'] = (question[:20] + '…') if len(question) > 20 else question
    save_conversations(conversations)

    return jsonify({
        'answer': answer,
        'retrieved_chunks': retrieved_chunks[:5],
        'conversation_id': conv['id'],
        'messages': conv['messages'],
        'use_rerank': use_rerank and bool(RERANK_MODEL)
    })


@app.route('/api/rag/conversations/', methods=['GET'])
def get_conversations():
    conversations = load_conversations()
    return jsonify([{
        'id': c['id'],
        'title': c['title'],
        'msg_count': len(c['messages']),
        'config': c.get('config', {'selected_docs': []})
    } for c in conversations])


@app.route('/api/rag/conversations/', methods=['POST'])
def create_conversation():
    data = request.get_json() or {}
    conversations = load_conversations()
    conv = {
        'id': uuid.uuid4().hex[:8],
        'title': data.get('title', '新对话'),
        'messages': [],
        'config': data.get('config', {'selected_docs': []})
    }
    conversations.append(conv)
    save_conversations(conversations)
    return jsonify(conv), 201


@app.route('/api/rag/conversations/<conv_id>/messages/', methods=['GET'])
def get_conversation_messages(conv_id):
    conversations = load_conversations()
    for c in conversations:
        if c['id'] == conv_id:
            return jsonify({'messages': c['messages']})
    return jsonify({'error': '未找到对话'}), 404


@app.route('/api/rag/conversations/delete/', methods=['POST'])
def delete_conversation():
    data = request.get_json()
    conv_id = data.get('id', '')
    conversations = load_conversations()
    conversations = [c for c in conversations if c['id'] != conv_id]
    save_conversations(conversations)
    return jsonify({'success': True})


@app.route('/api/rag/conversations/delete_message/', methods=['POST'])
def delete_message():
    data = request.get_json()
    conv_id = data.get('conversation_id', '')
    msg_index = data.get('index', -1)
    conversations = load_conversations()
    for c in conversations:
        if c['id'] == conv_id:
            if 0 <= msg_index < len(c['messages']):
                c['messages'] = c['messages'][:msg_index]
                save_conversations(conversations)
                return jsonify({'success': True, 'messages': c['messages']})
            break
    return jsonify({'error': '未找到消息'}), 404


@app.route('/api/rag/conversations/config/', methods=['POST'])
def update_conversation_config():
    data = request.get_json()
    conv_id = data.get('id', '')
    config = data.get('config', {})
    conversations = load_conversations()
    for c in conversations:
        if c['id'] == conv_id:
            c['config'] = config
            save_conversations(conversations)
            return jsonify({'success': True, 'config': config})
    return jsonify({'error': '未找到对话'}), 404


def load_doc_meta():
    if os.path.exists(DOC_META_FILE):
        with open(DOC_META_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {}


def save_doc_meta(meta):
    with open(DOC_META_FILE, 'w', encoding='utf-8') as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


@app.route('/api/rag/docs/meta/', methods=['GET'])
def get_doc_meta():
    return jsonify(load_doc_meta())


@app.route('/api/rag/docs/meta/', methods=['POST'])
def update_doc_meta():
    data = request.get_json()
    filename = data.get('filename', '')
    description = data.get('description', '')
    meta = load_doc_meta()
    if filename:
        if description:
            meta[filename] = description
        else:
            meta.pop(filename, None)
        save_doc_meta(meta)
        return jsonify({'success': True})
    return jsonify({'error': '缺少 filename'}), 400


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)
