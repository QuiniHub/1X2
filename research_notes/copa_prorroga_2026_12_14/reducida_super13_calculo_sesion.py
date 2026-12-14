import sys,itertools
sys.path.insert(0,sys.argv[1])
import j30
sys.stdout.reconfigure(encoding='utf-8')
# % PROBABLES de la captura de Marc (Losilla, 14/12 tarde)
cap=[(15,20,65),(6,10,84),(15,21,64),(61,22,17),(7,13,80),(20,23,57),(21,25,54),(20,24,56),(45,30,25),(30,26,44),(5,16,79),(23,26,51),(79,14,7),(57,23,20)]
R=[{'1':a/100,'X':b/100,'2':c/100} for a,b,c in cap]
A=[j30.ajusta(q) if i<11 else q for i,q in enumerate(R)]
# codigo de recubrimiento radio 1, longitud 5, 27 palabras: Hamming ternario [4,2] x coordenada libre
H=[(a,b,(a+b)%3,(a+2*b)%3) for a in range(3) for b in range(3)]
def codigo(libre):
    out=set()
    for h in H:
        for z in range(3):
            w=list(h); w.insert(libre,z); out.add(tuple(w))
    return out
def check(C):
    for w in itertools.product(range(3),repeat=5):
        if min(sum(x!=y for x,y in zip(w,c)) for c in C)>1: return False
    return True
assert all(check(codigo(l)) for l in range(5))
def reducida(triples,fijos,v):
    # fijos: dict idx->signo ; devuelve (P14 mejor, P14 medio, P13+ mejor, P13+ medio, Pfijos)
    pf=1; 
    for i,s in fijos.items(): pf*=v[i][s]
    p1=sum(pf/v[i][s]*(1-v[i][s]) for i,s in fijos.items())  # exactamente un fijo fallado
    masas=[]
    for libre in range(5):
        C=codigo(libre)
        for perms in itertools.product(list(itertools.permutations('1X2')),repeat=5):
            m=0
            for c in C:
                p=1
                for k,i in enumerate(triples): p*=v[i][perms[k][c[k]]]
                m+=p
            masas.append(m)
    mx=max(masas); md=sum(masas)/len(masas); mn=min(masas)
    return pf, pf*mx, pf*md, pf*mn, pf+p1*mx, pf+p1*md
def muestra(nombre,triples,fijos):
    for et,v in (("corregida prorroga",A),("cuotas 90'",R)):
        pf,a,b,c,d,e=reducida(triples,fijos,v)
        print(f"{nombre} [{et}]: fijos todos {pf*100:.2f} % | 14: mejor {a*100:.2f} medio {b*100:.2f} peor {c*100:.2f} % | 13+: mejor {d*100:.1f} medio {e*100:.1f} %")
marc_f={0:'2',1:'2',2:'2',4:'2',8:'1',9:'2',10:'2',12:'1',13:'1'}
muestra("MARC 5T super13 (P4,P6,P7,P8,P12)",[3,5,6,7,11],marc_f)
alt_f={0:'2',1:'2',2:'2',3:'1',4:'2',6:'2',7:'2',10:'2',12:'1'}
muestra("ALT 5T super13 (P6,P9,P10,P12,P14)",[5,8,9,11,13],alt_f)
alt2={0:'2',1:'2',3:'1',4:'2',6:'2',7:'2',10:'2',12:'1',5:'2'}
muestra("ALT2 5T super13 (P3,P9,P10,P12,P14)",[2,8,9,11,13],alt2)
def directo(nombre,s):
    s=s.split(); col=1
    for x in s: col*=len(x)
    for et,v in (("corregida",A),("90'",R)):
        d=j30.dist(s,v); print(f"{nombre} [{et}] {col} col {col*0.75:.2f} EUR: 14 {d[14]*100:.2f} % | 13+ {(d[13]+d[14])*100:.1f} % | 12+ {sum(d[12:])*100:.1f} %")
directo("Marc al directo 243","2 2 2 1X2 2 1X2 1X2 1X2 1 2 2 1X2 1 1")
directo("Directo 1T+3D 18","2 2 2 1 2 2 2 2 12 12 2 1X2 1 1X")
directo("Directo 3T 20,25 (P9,P10,P12)","2 2 2 1 2 2 2 2 1X2 1X2 2 1X2 1 1")
directo("Directo 1T+4D 36","2 2 2 1 2 12 2 2 12 12 2 1X2 1 1X")
for i in range(14): print(i+1, {k:round(x*100,1) for k,x in A[i].items()})
