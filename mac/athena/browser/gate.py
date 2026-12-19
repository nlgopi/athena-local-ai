"""The only way out for Athena's browser: a loopback proxy on a random port.
- Every address is resolved here and must be public, and the connection goes to the address that was checked, so a
  web page can never reach the Mac, the GX10 or anything else on the home network.
- Ad and tracking hosts are refused, which also makes pages load faster.
- Search results and saved reports are served as http://athena.results/... so Back works on them."""
import asyncio as aio,ipaddress,socket,re
LOCAL='athena.results'
ADS=tuple('''doubleclick.net googlesyndication.com googleadservices.com google-analytics.com googletagmanager.com googletagservices.com
adservice.google.com connect.facebook.net hotjar.com hotjar.io clarity.ms scorecardresearch.com quantserve.com criteo.com criteo.net taboola.com
outbrain.com adnxs.com rubiconproject.com pubmatic.com openx.net amazon-adsystem.com moatads.com branch.io mixpanel.com segment.io
fullstory.com mouseflow.com crazyegg.com bat.bing.com analytics.tiktok.com snap.licdn.com px.ads.linkedin.com chartbeat.com newrelic.com
nr-data.net adsrvr.org demdex.net omtrdc.net casalemedia.com bluekai.com onesignal.com pushengage.com webpushr.com'''.split())
def public(ip):
    a=ipaddress.ip_address(ip)
    if getattr(a,'ipv4_mapped',None):a=a.ipv4_mapped
    return a.is_global and not a.is_multicast and not a.is_reserved and (a.version==4 or a in ipaddress.ip_network('2000::/3'))
class Gate:
    def __init__(self):self.pages={};self.dns={};self.port=0;self.refused=''
    async def start(self):
        self.server=await aio.start_server(self.client,'127.0.0.1',0);self.port=self.server.sockets[0].getsockname()[1];return self
    async def resolve(self,host):
        loop=aio.get_running_loop();hit=self.dns.get(host)
        if hit and loop.time()-hit[0]<120:return hit[1]
        ips=list(dict.fromkeys(x[4][0] for x in await loop.getaddrinfo(host,443,type=socket.SOCK_STREAM)))
        if not ips or not all(public(i) for i in ips):raise PermissionError(host)
        ips.sort(key=lambda i:':' in i);self.dns[host]=(loop.time(),ips);return ips
    async def pipe(self,r,w):
        try:
            while data:=await r.read(65536):w.write(data);await w.drain()
        except (OSError,aio.IncompleteReadError):pass
        finally:
            try:w.close()
            except Exception:pass
    async def client(self,r,w):
        try:
            head=await aio.wait_for(r.readuntil(b'\r\n\r\n'),10)
            verb,target,_=head.split(b'\r\n',1)[0].decode('latin1').split(' ',2)
            if verb!='CONNECT':
                m=re.match(r'http://([^/:]+)(?::80)?(/.*)?$',target)
                if not m:raise PermissionError(target)
                if m[1]==LOCAL:
                    body=self.pages.get(m[2] or '/')
                    data=(body or '<p>This page has expired.').encode()
                    w.write(b'HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\nContent-Security-Policy: default-src \'none\'; style-src \'unsafe-inline\'; img-src data:\r\nContent-Length: '+str(len(data)).encode()+b'\r\n\r\n'+data)
                else:w.write(('HTTP/1.1 307 Upgrade\r\nLocation: https://'+m[1]+(m[2] or '/')+'\r\nConnection: close\r\nContent-Length: 0\r\n\r\n').encode('latin1'))
                await w.drain();w.close();return
            host,_,port=target.rpartition(':');host=host.strip('[]').lower().rstrip('.')
            if port!='443' or '.' not in host or host.endswith(ADS) and (host in ADS or any(host.endswith('.'+a) for a in ADS)):raise PermissionError(host)
            up=None
            for ip in (await self.resolve(host))[:3]:
                try:up=await aio.wait_for(aio.open_connection(ip,443),4);break
                except (OSError,aio.TimeoutError):continue
            if not up:raise OSError(host)
            w.write(b'HTTP/1.1 200 OK\r\n\r\n');await w.drain()
            await aio.gather(self.pipe(r,up[1]),self.pipe(up[0],w))
        except Exception as e:
            if isinstance(e,PermissionError):self.refused=str(e)
            try:w.write(b'HTTP/1.1 403 Blocked\r\nContent-Length: 0\r\nConnection: close\r\n\r\n');await w.drain();w.close()
            except Exception:pass
