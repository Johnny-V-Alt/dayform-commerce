"""Loopback-only REAL embedding and cross-encoder inference for local evaluation.

Install sentence-transformers in a separate environment. No fixed vectors or
handwritten relevance scores. Models and caches stay outside the repository.
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import time

EMBEDDING_MODEL='intfloat/multilingual-e5-small'
RERANK_MODEL='cross-encoder/mmarco-mMiniLMv2-L12-H384-v1'
EMBEDDING_REVISION='614241f622f53c4eeff9890bdc4f31cfecc418b3'
RERANK_REVISION='1427fd652930e4ba29e8149678df786c240d8825'


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,required=True)
    parser.add_argument('--usage-log',type=Path,required=True)
    parser.add_argument('--port',type=int,default=11435)
    args=parser.parse_args()
    import torch
    from sentence_transformers import SentenceTransformer,CrossEncoder
    torch.set_num_threads(2)
    encoder=SentenceTransformer(EMBEDDING_MODEL,revision=EMBEDDING_REVISION,cache_folder=str(args.cache),device='cpu',trust_remote_code=False)
    encoder.max_seq_length=512
    reranker=CrossEncoder(RERANK_MODEL,revision=RERANK_REVISION,cache_folder=str(args.cache),device='cpu',max_length=512,trust_remote_code=False)
    args.usage_log.parent.mkdir(parents=True,exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):
            pass

        def reply(self,status,data):
            raw=json.dumps(data).encode()
            self.send_response(status);self.send_header('Content-Type','application/json')
            self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)

        def do_GET(self):
            if self.path!='/health':
                return self.reply(404,{'error':'not_found'})
            self.reply(200,{'status':'ready','embedding_model':EMBEDDING_MODEL,'rerank_model':RERANK_MODEL,
                'embedding_revision':EMBEDDING_REVISION,
                'rerank_revision':RERANK_REVISION,
                'embedding_dimensions':384,'real_inference':True,'device':'cpu'})

        def do_POST(self):
            tick=time.perf_counter()
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 1<=length<=300000:
                    return self.reply(413,{'error':'request_size'})
                body=json.loads(self.rfile.read(length))
                if self.path=='/embeddings' and body.get('model')==EMBEDDING_MODEL:
                    texts=body.get('input');texts=[texts] if isinstance(texts,str) else texts
                    if not isinstance(texts,list) or not 1<=len(texts)<=24 or any(not isinstance(t,str) or len(t)>16000 for t in texts):
                        return self.reply(422,{'error':'invalid_input'})
                    if body.get('dimensions',384)!=384:
                        return self.reply(422,{'error':'dimensions_must_be_384'})
                    # E5 query:/passage: prefixes are supplied by the client.
                    tokenized=encoder.tokenizer(texts,padding=True,truncation=True,max_length=512,return_tensors='pt')
                    tokens=int(tokenized['attention_mask'].sum())
                    vectors=encoder.encode(texts,batch_size=8,normalize_embeddings=True,show_progress_bar=False)
                    data={'data':[{'index':i,'embedding':v.tolist()} for i,v in enumerate(vectors)],
                        'usage':{'prompt_tokens':tokens,'total_tokens':tokens},'model':EMBEDDING_MODEL}
                    record={'kind':'embedding','model':EMBEDDING_MODEL,'input_tokens':tokens,'items':len(texts),
                        'purpose':'passage' if all(t.startswith('passage: ') for t in texts) else 'query'}
                elif self.path=='/rerank' and body.get('model')==RERANK_MODEL:
                    query,docs=body.get('query'),body.get('documents')
                    if not isinstance(query,str) or len(query)>1000 or not isinstance(docs,list) or not 1<=len(docs)<=12 or any(not isinstance(t,str) or len(t)>16000 for t in docs):
                        return self.reply(422,{'error':'invalid_rerank_input'})
                    top_n=body.get('top_n',5)
                    if type(top_n) is not int or not 1<=top_n<=12:
                        return self.reply(422,{'error':'invalid_top_n'})
                    pairs=[[query,d] for d in docs]
                    batch=reranker.tokenizer([query]*len(docs),docs,padding=True,truncation=True,max_length=512,return_tensors='pt')
                    tokens=int(batch['attention_mask'].sum())
                    scores=reranker.predict(pairs,batch_size=4,show_progress_bar=False)
                    order=sorted(range(len(scores)),key=lambda i:float(scores[i]),reverse=True)[:top_n]
                    data={'results':[{'index':i,'relevance_score':float(scores[i])} for i in order],
                        'usage':{'input_tokens':tokens},'model':RERANK_MODEL}
                    record={'kind':'rerank','model':RERANK_MODEL,'input_tokens':tokens,'items':len(docs)}
                else:
                    return self.reply(404,{'error':'route_or_model_not_allowed'})
                record['elapsed_ms']=round((time.perf_counter()-tick)*1000,3)
                with args.usage_log.open('a',encoding='utf-8') as f:
                    f.write(json.dumps(record)+'\n')
                self.reply(200,data)
            except Exception as exc:
                self.reply(500,{'error_type':type(exc).__name__})

    print(json.dumps({'status':'ready','port':args.port,'embedding_model':EMBEDDING_MODEL,'rerank_model':RERANK_MODEL}),flush=True)
    HTTPServer(('127.0.0.1',args.port),Handler).serve_forever()


if __name__=='__main__':
    main()
