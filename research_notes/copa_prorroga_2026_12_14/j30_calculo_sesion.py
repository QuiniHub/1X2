import json,sys,itertools
sys.stdout.reconfigure(encoding='utf-8')
fl=json.load(open('C:/Users/marcr/1X2/data/memoria_ia/fuente_losilla.json',encoding='utf-8'))
M=fl['probabilidades']['partidos_1x2']
NOM=[f"{m['local']} - {m['visitante']}" for m in M]
R=[{k:m['fuentes_detalle']['real'][k]/100 for k in '1X2'} for m in M]
LAE=[{k:m['fuentes_detalle']['lae'][k]/100 for k in '1X2'} for m in M]
COPA=set(range(0,11))          # P1..P11
K=0.39                           # medido ESPN 418 partidos: de los empates a los 90', el 39 % sigue en empate tras la prorroga
def ajusta(q):
    libre=q['X']*(1-K); s=q['1']+q['2']
    return {'1':q['1']+libre*q['1']/s,'X':q['X']*K,'2':q['2']+libre*q['2']/s}
A=[ajusta(q) if i in COPA else q for i,q in enumerate(R)]
def p14(sig,v):
    r=1
    for s,q in zip(sig,v): r*=sum(q[c] for c in s)
    return r
def dist(sig,v):
    d=[1.0]
    for s,q in zip(sig,v):
        a=sum(q[c] for c in s); n=[0.0]*(len(d)+1)
        for k,x in enumerate(d): n[k]+=x*(1-a); n[k+1]+=x*a
        d=n
    return d
def mejor(T,D,v):
    # por partido: mejor fijo, mejor doble, triple; elegir asignacion que maximiza P14 (greedy exacto por log-ganancia via enumeracion de combinaciones)
    import math
    base=[max(q.values()) for q in v]
    dob=[sum(sorted(q.values())[1:]) for q in v]
    best=(0,None)
    idx=range(14)
    for ts in itertools.combinations(idx,T):
        rest=[i for i in idx if i not in ts]
        gan=sorted(rest,key=lambda i:dob[i]/base[i],reverse=True)[:D]
        p=1
        for i in idx: p*= 1 if i in ts else dob[i] if i in gan else base[i]
        if p>best[0]: best=(p,(ts,tuple(gan)))
    ts,ds=best[1]; sig=[]
    for i,q in enumerate(v):
        o=sorted('1X2',key=lambda c:q[c],reverse=True)
        sig.append('1X2' if i in ts else ''.join(sorted(o[:2],key='1X2'.index)) if i in ds else o[0])
    return sig,best[0]
if __name__=='__main__':
    for i in range(14): print(f"P{i+1:<2} {NOM[i]:32} 90': {R[i]['1']*100:3.0f}/{R[i]['X']*100:3.0f}/{R[i]['2']*100:3.0f}   quiniela: {A[i]['1']*100:4.1f}/{A[i]['X']*100:4.1f}/{A[i]['2']*100:4.1f}   masa LAE: {LAE[i]['1']*100:.0f}/{LAE[i]['X']*100:.0f}/{LAE[i]['2']*100:.0f}")
    print('X esperadas: cuotas 90 %.2f | ajustado %.2f'%(sum(q['X'] for q in R),sum(q['X'] for q in A)))
    for T,D in ((0,0),(1,3),(0,5),(1,4),(2,3),(0,6),(3,3),(2,4)):
        s,p=mejor(T,D,A); col=3**T*2**D
        print(f"{T}T+{D}D {col:4d} col {col*0.75:6.2f} EUR | {' '.join(s)} | P14 ajustado {p*100:.2f} % (con cuotas 90': {p14(s,R)*100:.2f} %)")
    for nombre,s in (("web 1T+3D","2 2 2 1 2 2 2 2 1X 1X2 2 X2 1 1X"),("web base 13,50","2 2 2 1 2 2 2 12 1X2 2 2 1X2 1 1"),("web 2T+3D","2 2 2 1 2 X2 2 2 1X2 1X2 2 X2 1 1X")):
        s=s.split(); print(f"{nombre}: {' '.join(s)} | ajustado {p14(s,A)*100:.2f} % | cuotas 90' {p14(s,R)*100:.2f} %")

def informe(nombre,s):
    s=s.split(); col=1
    for x in s: col*=len(x)
    d=dist(s,A); d90=dist(s,R)
    print(f"{nombre}: {col} col {col*0.75:.2f} EUR | 14: {d[14]*100:.2f} % | 13+: {(d[13]+d[14])*100:.1f} % | 12+: {sum(d[12:])*100:.1f} %   (con cuotas a 90': 14 {d90[14]*100:.2f} %, 13+ {(d90[13]+d90[14])*100:.1f} %)")
