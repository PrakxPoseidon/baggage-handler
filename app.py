from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlsplit,parse_qs
from functools import lru_cache
from threading import Lock, Event, Thread
import os,time,json,traceback
from seed import ROOT,STATIONS
from agents import orchestrate
from storage import MODE,read,DB
import chat,portfolio,investigate,workflow
DESTINATIONS=["FRA","LHR","SIN"]



lock=Lock()
snapshot=None
updated=0

@lru_cache(maxsize=20)
def report(station,cancel,destination):
    data=snapshot
    if cancel:
        data=data|{'flight_leg':[r|{'flight_status':'Cancelled'} if r['flight_number']==cancel else r for r in data['flight_leg']]}
    result=orchestrate(data,station,destination)
    if not cancel:workflow.sync(result)
    return json.dumps(result|dict(source=MODE,stations=STATIONS,provider=chat.PROVIDER,configured={k:chat.providers(k) for k in chat.KEYS})).encode()

def query(station,cancel,refresh,destination="All"):
    global snapshot,updated
    with lock:
        if snapshot is None or refresh or time.monotonic()-updated>60:
            current=read()
            snapshot=current
            report.cache_clear()
            try:report('All','','All')
            except Exception:
                snapshot=None
                raise
            updated=time.monotonic()
        if destination not in ["All",*DESTINATIONS] or station not in ['All',*STATIONS] or (cancel and cancel not in {r['flight_number'] for r in snapshot['flight_leg']}):
            raise ValueError('Unknown filter')
        return report(station,cancel,destination)

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path not in ('/api/chat','/api/case','/api/investigate','/api/workflow'):return self.send_error(404)
        if self.headers.get_content_type()!='application/json' or self.headers.get('Sec-Fetch-Site','same-origin')!='same-origin':
            return self.send_error(403)
        try:
            size=int(self.headers.get('Content-Length','0'))
            if not 0<size<=48000:raise ValueError()
            payload=json.loads(self.rfile.read(size))
            if self.path=='/api/workflow':
                try:
                    with lock:
                        detail=workflow.update(payload)
                        report.cache_clear()
                    return self.json_response(detail)
                except ValueError as exc:return self.json_response({'error':str(exc)},400)
            if self.path=='/api/case':
                try:result=portfolio.change(payload)
                except ValueError as exc:return self.json_response({'error':str(exc)},400)
                return self.json_response(result)
            if not 0<len(payload['question'].strip())<=1500:raise ValueError()
            if self.path=='/api/investigate':
                self.send_response(200)
                self.send_header('Content-Type','application/x-ndjson')
                self.send_header('Cache-Control','no-store')
                self.end_headers()
                def emit(row):
                    self.wfile.write((json.dumps(row)+chr(10)).encode())
                    self.wfile.flush()
                try:emit({'result':investigate.run(payload,query,emit)})
                except (ConnectionResetError,BrokenPipeError):return
                except Exception:
                    traceback.print_exc()
                    emit({'error':'Could not verify this selection. Check your tag and filters.'})
                return
            station=payload.get('station','All')
            dest=payload.get('destination','All')
            cancel=payload.get('cancel','')
            scope=f'{station} / {dest}'+(f' / simulated cancellation {cancel}' if cancel else '')
            data=json.loads(query(station,cancel,False,dest))
            body=json.dumps(chat.answer(payload,data,scope)).encode()
        except (ValueError,TypeError,KeyError,AttributeError):return self.send_error(400)
        except Exception:return self.send_error(503)
        self.send_response(200)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def json_response(self,obj,status=200):
        body=json.dumps(obj).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u=urlsplit(self.path)
        params=parse_qs(u.query)
        def arg(k,d=''):return params.get(k,[d])[0]
        if u.path=='/api/workflow':
            return self.json_response(workflow.view(arg('tag')))
        if u.path in ('/api/history','/api/case','/api/export'):
            try:
                q={k:v[0] for k,v in params.items()}
                if u.path=='/api/history':return self.json_response(portfolio.dashboard(q))
                if u.path=='/api/case':return self.json_response(portfolio.detail(arg('tag')))
                import io,csv
                stream=io.StringIO()
                writer=csv.writer(stream)
                records=portfolio.export(q)
                if records:
                    writer.writerow(records[0].keys())
                    for row in records:
                        writer.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row.values()])
                body=stream.getvalue().encode('utf-8-sig')
                self.send_response(200)
                self.send_header('Content-Type','text/csv')
                self.send_header('Content-Disposition','attachment; filename="Relay-incidents.csv"')
                self.end_headers()
                self.wfile.write(body)
                return
            except ValueError as exc:return self.json_response({'error':str(exc)},400)
        if u.path=='/api':
            try:body=query(arg('station','All'),arg('cancel'),arg('refresh')=='1',arg('destination','All'))
            except Exception as exc:
                traceback.print_exc()
                invalid=str(exc)=='Unknown filter'
                msg='Unknown filter or flight. Reset the filters.' if invalid else (
                    'Databricks could not load the reports. Check .env and warehouse access.' if MODE=='databricks'
                    else 'SQLite reports unavailable. Run python storage.py to verify the local database.')
                body=json.dumps({'error':msg}).encode()
                self.send_response(400 if invalid else 503)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            mime='application/json'
        elif u.path in ('/','/operations','/chat','/app.js','/chat.js','/style.css','/studio.css','/studio.js','/coast.svg','/nav.js'):
            page={'/':'studio.html','/chat':'chat.html','/operations':'index.html'}.get(u.path,u.path[1:])
            body=(ROOT/page).read_bytes()
            mime={'.html':'text/html','.js':'text/javascript','.css':'text/css','.svg':'image/svg+xml'}[os.path.splitext(page)[1]]
        else:return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(body)))
        self.end_headers()
        self.wfile.write(body)

def monitor(stop):
    """Refresh local source changes independently of active browser tabs."""
    previous=None
    while not stop.is_set():
        try:
            mark=tuple(path.stat().st_mtime_ns if path.exists() else 0 for path in
                       (DB,DB.with_name(DB.name+'-wal')))
            if mark!=previous:
                query('All','',True)
                previous=mark
        except Exception:
            traceback.print_exc()
        stop.wait(3)

def run(open_browser=False):
    import webbrowser
    port=int(os.getenv('PORT') or 0)
    with ThreadingHTTPServer(('127.0.0.1',port),Handler) as server:
        address=f'http://127.0.0.1:{server.server_port}/'
        print(f'Relay ({MODE}) {address}  |  Keep this terminal open.',flush=True)
        stop=Event()
        if MODE=='sqlite':
            Thread(target=monitor,args=(stop,),daemon=True).start()
        if open_browser:
            webbrowser.open(address+('chat?setup=1' if os.getenv('RELAY_OPEN_CHAT')=='1' else ''))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:stop.set()

if __name__=='__main__':
    run()
