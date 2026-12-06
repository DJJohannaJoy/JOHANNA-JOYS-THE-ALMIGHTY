"""One bounded request budget and durable successful probes for both adapters."""
import asyncio,hashlib,json,threading,time,uuid,os
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
from pathlib import Path

class RateLimited(RuntimeError):
    def __init__(self,message,retry_after=None):
        super().__init__(message)
        self.retry_after=30. if retry_after is None else float(retry_after)

def retry_delay(value):
    try:return max(0,float(value))
    except (ValueError,TypeError):
        try:return max(0,parsedate_to_datetime(value).timestamp()-time.time())
        except (ValueError,TypeError,AttributeError):return 30.

@contextmanager
def service_state(path):
    """A short file lock shares pacing across simultaneously open app windows."""
    handle=None;locked=False;locking=False
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        handle=path.with_suffix('.lock').open('a+b')
        handle.seek(0)
        if not handle.read(1):handle.write(b' ');handle.flush()
        handle.seek(0)
        locking=True
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        locked=True
    except OSError as exc:
        if handle:handle.close()
        if not locking:raise RuntimeError('Gemeinsame Online-Steuerung nicht schreibbar: '+str(path)) from exc
        yield None;return
    try:
        try:state=json.loads(path.read_text(encoding='utf-8'))
        except (OSError,ValueError):state={}
        original=dict(state)
        yield state
        if state!=original:
            temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
            temp.write_text(json.dumps(state),encoding='utf-8');temp.replace(path)
    finally:
        if locked:
            handle.seek(0)
            if os.name=='nt':msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
        handle.close()

class RequestGate:
    def __init__(self,limit=2,interval=2.,state_path=None):
        self.limit=limit;self.interval=interval;self.base_interval=interval;self.successes=0;self.active=0;self.next_start=0.;self.lock=threading.Lock();self.waiting=[];self.lanes={};self.last_lane=None
        self.state_path=Path(state_path) if state_path else None
        self.pause_until=0.;self.epoch=0
        # After a limit notice: one request at a time at a steady pace that
        # creeps back up, instead of bursting into the next limit.
        self.careful_until=0.
    def _ticket(self,lane=None):
        token=object()
        with self.lock:self.waiting.append(token);self.lanes[token]=lane
        return token
    def _discard(self,token):
        with self.lock:
            if token in self.waiting:self.waiting.remove(token)
            self.lanes.pop(token,None)
    def _try(self,token):
        with self.lock:
            now=time.monotonic()
            # Alternate adapters when both have ready fingerprints. A backlog
            # of ShazamIO clips must not push MIX-ID behind the entire queue.
            first=next((t for t in self.waiting if self.lanes[t]!=self.last_lane),self.waiting[0] if self.waiting else None)
            careful=time.time()<self.careful_until
            if first is not token or self.active>=(1 if careful else self.limit) or now<self.next_start or time.time()<self.pause_until:return False
            if self.state_path:
                with service_state(self.state_path) as state:
                    if state is None:return False
                    self.pause_until=max(self.pause_until,state.get('pause_until',0))
                    self.careful_until=max(self.careful_until,state.get('backoff_until',0))
                    if state.get('backoff_until',0)>time.time():self.interval=max(self.base_interval,state.get('interval',self.base_interval))
                    else:self.interval=self.base_interval
                    if self.active>=(1 if time.time()<self.careful_until else self.limit):return False
                    if state.get('recovery_until',0)>time.time():self.epoch=max(self.epoch,int(state.get('recovery_epoch',0)))
                    remaining=self.pause_until-time.time()
                    if remaining>0 or time.time()<state.get('next_start',0):return False
                    state['next_start']=time.time()+self.interval
            self.waiting.remove(token);self.last_lane=self.lanes.pop(token,None)
            self.active+=1;self.next_start=now+self.interval;return True
    def _notice(self,notice,last):
        if notice and time.monotonic()-last>=1:
            delay=max(0,self.pause_until-time.time())
            notice(f'Anfragelimit · automatischer Wiederholungsversuch in {delay:.0f} s' if delay else 'Online-Anfrage wird automatisch zugeteilt · keine Bedienung nötig')
            return time.monotonic()
        return last
    def recover(self,error,epoch):
        with self.lock:
            if epoch<self.epoch:return True
            delay=max(0,error.retry_after)
            self.pause_until=max(self.pause_until,time.time()+delay)
            # Multiplicative slow-down on a limit notice, additive speed-up on
            # success (see successful): settles at what the service allows.
            self.interval=min(15.,max(6.,self.interval*1.5))
            self.successes=0
            self.epoch+=1
            self.careful_until=time.time()+max(600.,delay)
            if self.state_path:
                with service_state(self.state_path) as state:
                    if state is not None:
                        state['pause_until']=max(state.get('pause_until',0),self.pause_until)
                        state['interval']=max(state.get('interval',0),self.interval)
                        state['successes']=0
                        # Slower pacing only until replies succeed again (see successful).
                        state['backoff_until']=time.time()+max(600.,delay)
                        state['recovery_epoch']=self.epoch
                        state['recovery_until']=time.time()+300
            return True
    def successful(self,epoch):
        """Gradually recover throughput after two valid replies, including no-match."""
        with self.lock:
            # Every valid reply counts, also one sent before the latest limit
            # notice or by another window: the slower pacing used to stay for
            # up to ten minutes because such replies were ignored.
            if self.state_path:
                with service_state(self.state_path) as state:
                    if state is None:return
                    state['successes']=int(state.get('successes',0))+1
                    if state['successes']>=3:
                        self.interval=max(self.base_interval,float(state.get('interval',self.interval))-.5)
                        state['interval']=self.interval;state['successes']=0
                        if self.interval<=self.base_interval:state['backoff_until']=0;self.careful_until=0.
            else:
                self.successes+=1
                if self.successes>=3:
                    self.interval=max(self.base_interval,self.interval-.5);self.successes=0
                    if self.interval<=self.base_interval:self.careful_until=0.
    def acquire(self,cancel,notice=None,lane=None):
        ticket=self._ticket(lane)
        last=0.
        try:
            while not cancel.is_set():
                if self._try(ticket):return self.epoch
                last=self._notice(notice,last)
                cancel.wait(.05)
            raise RuntimeError('Scan wurde abgebrochen.')
        finally:self._discard(ticket)
    async def async_acquire(self,cancel,notice=None,lane=None):
        ticket=self._ticket(lane)
        last=0.
        try:
            while not cancel.is_set():
                if self._try(ticket):return self.epoch
                last=self._notice(notice,last)
                await asyncio.sleep(.05)
            raise RuntimeError('Scan wurde abgebrochen.')
        finally:self._discard(ticket)
    def release(self):
        with self.lock:self.active-=1

class ShazamHTTP:
    """Single HTTP attempt: no library's hidden twenty-attempt retry loop."""
    async def __aenter__(self):
        import aiohttp
        self.session=aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20,connect=8))
        return self
    async def __aexit__(self,*args):await self.session.close()
    async def request(self,method,url,**kwargs):
        payload=kwargs.get('json')
        if isinstance(payload,dict) and 'signature' in payload and 'timestamp' in payload:
            # Fingerprints are reusable; the request time must reflect the send,
            # including time spent waiting for service recovery or other probes.
            kwargs['json']={**payload,'timestamp':int(time.time()*1000)}
        async with self.session.request(method,url,**kwargs) as response:
            if response.status==429:
                retry=response.headers.get('Retry-After','')
                raise RateLimited('Shazam: Anfragelimit (HTTP 429)'+(' · erneut nach '+retry+' s' if retry.isdigit() else ' · später erneut prüfen'),retry_delay(retry))
            response.raise_for_status()
            if response.content_type!='application/json':
                raise RuntimeError('Shazam antwortet ohne JSON: '+response.content_type)
            return await response.json()

def probe_cache(data,mix,position,adapter):
    mix=Path(mix)
    try:stat=mix.stat()
    except OSError:return None
    key=hashlib.sha256(json.dumps(('online-v1',str(mix.resolve()),stat.st_size,stat.st_mtime_ns,
                                 round(float(position),3),adapter)).encode()).hexdigest()
    return Path(data)/'Online-Proben'/(key+'.json')

def read_probe(path):
    if path is None:return None
    try:
        value=json.loads(path.read_text(encoding='utf-8'))
        return value if value.get('completed') is True else None
    except (OSError,ValueError,TypeError):return None

def save_probe(path,record):
    if path is None:return
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        temp=path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
        temp.write_text(json.dumps({'completed':True,'record':record},ensure_ascii=False),encoding='utf-8')
        temp.replace(path)
    except OSError:pass
