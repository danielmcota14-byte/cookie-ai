#!/usr/bin/env python3
"""cookiec — compilador nativo de CookieScript.

CookieScript (.cookie) -> C -> binário nativo (via gcc/clang). O programa final
não usa Python nem interpretador. Tipos são inferidos; cada função é
especializada (monomorfizada) por combinação de tipos de argumentos.

Segurança em tempo de execução: limites de vetor, estouro de inteiro e divisão
por zero abortam com mensagem (código 101), nunca corrompem memória.

Uso:
  python3 cookiec.py build arq.cookie [-o saida] [--rapido]
  python3 cookiec.py run   arq.cookie [--rapido] [-- args do programa]
  python3 cookiec.py c     arq.cookie          # imprime o C gerado
"""
import os, re, subprocess, sys, tempfile, shutil


class CkError(Exception):
    def __init__(self, msg, line=0):
        super().__init__(msg)
        self.msg, self.line = msg, line


# ───────────────────────── léxico ─────────────────────────
KW = {"fn", "se", "senao", "enquanto", "para", "em", "retorna", "verdadeiro",
      "falso", "e", "ou", "nao", "parar", "continuar", "tente", "pega"}
TOK = re.compile(r'''
  (?P<ws>[ \t\r]+)
 |(?P<comment>(?://|\#)[^\n]*)
 |(?P<nl>\n)
 |(?P<num>\d[\d_]*\.\d[\d_]*(?:[eE][+-]?\d+)?|\d[\d_]*)
 |(?P<str>"(?:\\.|[^"\\])*")
 |(?P<id>[^\W\d]\w*)
 |(?P<op>\*\*|==|!=|<=|>=|\+=|-=|\*=|/=|%=|[-+*/%<>=(){}\[\],;])
''', re.X)


def lex(src, line0=1):
    toks, i, line, depth = [], 0, line0, 0
    while i < len(src):
        m = TOK.match(src, i)
        if not m:
            raise CkError(f"caractere inesperado {src[i]!r}", line)
        k, v = m.lastgroup, m.group()
        i = m.end()
        if k in ("ws", "comment"):
            continue
        if k == "nl":
            if depth == 0:
                toks.append(("nl", v, line))
            line += 1
            continue
        if k == "id" and v in KW:
            k = "kw"
        if k == "op":
            depth += (v in "([") - (v in ")]")
        toks.append((k, v, line))
        line += v.count("\n")
    toks.append(("eof", "", line))
    return toks


# ───────────────────────── sintaxe ─────────────────────────
class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def pk(self):
        return self.t[self.i]

    def nx(self):
        t = self.t[self.i]
        self.i += 1
        return t

    def isop(self, v):
        t = self.pk()
        return t[0] == "op" and t[1] == v

    def iskw(self, v):
        t = self.pk()
        return t[0] == "kw" and t[1] == v

    def eat_op(self, v):
        t = self.pk()
        if not (t[0] == "op" and t[1] == v):
            raise CkError(f"esperava '{v}', achei {t[1]!r}", t[2])
        return self.nx()

    def skipnl(self):
        while self.pk()[0] == "nl" or self.isop(";"):
            self.i += 1

    # programa / blocos
    def program(self):
        out = []
        self.skipnl()
        while self.pk()[0] != "eof":
            out.append(self.stmt())
            self.skipnl()
        return out

    def block(self):
        self.eat_op("{")
        out = []
        self.skipnl()
        while not self.isop("}"):
            if self.pk()[0] == "eof":
                raise CkError("bloco sem '}'", self.pk()[2])
            out.append(self.stmt())
            self.skipnl()
        self.eat_op("}")
        return out

    def stmt(self):
        k, v, line = self.pk()
        if k == "kw":
            if v == "fn":
                self.nx()
                nm = self.nx()
                if nm[0] != "id":
                    raise CkError("nome de função esperado", line)
                self.eat_op("(")
                ps = []
                while not self.isop(")"):
                    p = self.nx()
                    if p[0] != "id":
                        raise CkError("parâmetro esperado", line)
                    ps.append(p[1])
                    if self.isop(","):
                        self.nx()
                self.eat_op(")")
                return ("fn", line, nm[1], ps, self.block())
            if v == "se":
                self.nx()
                arms = [(self.expr(), None)]
                arms[0] = (arms[0][0], self.block())
                els = None
                while True:
                    save = self.i
                    self.skipnl()
                    if self.iskw("senao"):
                        self.nx()
                        if self.iskw("se"):
                            self.nx()
                            c = self.expr()
                            arms.append((c, self.block()))
                            continue
                        els = self.block()
                    else:
                        self.i = save
                    break
                return ("if", line, arms, els)
            if v == "enquanto":
                self.nx()
                c = self.expr()
                return ("while", line, c, self.block())
            if v == "para":
                self.nx()
                var = self.nx()
                if var[0] != "id":
                    raise CkError("variável do 'para' esperada", line)
                if not self.iskw("em"):
                    raise CkError("faltou 'em' no 'para'", line)
                self.nx()
                it = self.expr()
                return ("for", line, var[1], it, self.block())
            if v == "retorna":
                self.nx()
                if self.pk()[0] in ("nl", "eof") or self.isop("}") or self.isop(";"):
                    return ("ret", line, None)
                return ("ret", line, self.expr())
            if v in ("parar", "continuar"):
                self.nx()
                return (v, line)
            if v in ("tente", "pega"):
                raise CkError("'tente/pega' ainda não existe no compilador nativo "
                              "(erros de execução abortam com mensagem)", line)
        e = self.expr()
        t = self.pk()
        if t[0] == "op" and t[1] in ("=", "+=", "-=", "*=", "/=", "%="):
            self.nx()
            if e[0] not in ("id", "idx"):
                raise CkError("lado esquerdo da atribuição inválido", line)
            r = self.expr()
            if t[1] != "=":
                r = ("bin", line, t[1][0], e, r)
            return ("assign", line, e, r)
        return ("expr", line, e)

    # expressões (precedência crescente)
    def expr(self):
        return self.p_or()

    def p_or(self):
        l = self.p_and()
        while self.iskw("ou"):
            ln = self.nx()[2]
            l = ("bin", ln, "ou", l, self.p_and())
        return l

    def p_and(self):
        l = self.p_not()
        while self.iskw("e"):
            ln = self.nx()[2]
            l = ("bin", ln, "e", l, self.p_not())
        return l

    def p_not(self):
        if self.iskw("nao"):
            ln = self.nx()[2]
            return ("un", ln, "nao", self.p_not())
        return self.p_cmp()

    def p_cmp(self):
        l = self.p_add()
        while self.pk()[0] == "op" and self.pk()[1] in ("==", "!=", "<", ">", "<=", ">="):
            t = self.nx()
            l = ("bin", t[2], t[1], l, self.p_add())
        return l

    def p_add(self):
        l = self.p_mul()
        while self.pk()[0] == "op" and self.pk()[1] in ("+", "-"):
            t = self.nx()
            l = ("bin", t[2], t[1], l, self.p_mul())
        return l

    def p_mul(self):
        l = self.p_un()
        while self.pk()[0] == "op" and self.pk()[1] in ("*", "/", "%"):
            t = self.nx()
            l = ("bin", t[2], t[1], l, self.p_un())
        return l

    def p_un(self):
        if self.isop("-"):
            ln = self.nx()[2]
            return ("un", ln, "-", self.p_un())
        return self.p_pow()

    def p_pow(self):
        b = self.p_post()
        if self.isop("**"):
            ln = self.nx()[2]
            return ("bin", ln, "**", b, self.p_un())  # associa à direita
        return b

    def p_post(self):
        e = self.p_prim()
        while True:
            if self.isop("(") and e[0] == "id":
                ln = self.nx()[2]
                args = []
                while not self.isop(")"):
                    args.append(self.expr())
                    if self.isop(","):
                        self.nx()
                    elif not self.isop(")"):
                        raise CkError("esperava ',' ou ')'", self.pk()[2])
                self.eat_op(")")
                e = ("call", ln, e[2], args)
            elif self.isop("["):
                ln = self.nx()[2]
                i = self.expr()
                self.eat_op("]")
                e = ("idx", ln, e, i)
            else:
                return e

    def p_prim(self):
        k, v, line = self.nx()
        if k == "num":
            return ("num", line, v.replace("_", ""))
        if k == "str":
            return ("str", line, parse_str(v[1:-1], line))
        if k == "id":
            return ("id", line, v)
        if k == "kw" and v in ("verdadeiro", "falso"):
            return ("bool", line, v == "verdadeiro")
        if k == "op" and v == "(":
            e = self.expr()
            self.eat_op(")")
            return e
        if k == "op" and v == "[":
            items = []
            while not self.isop("]"):
                items.append(self.expr())
                if self.isop(","):
                    self.nx()
                elif not self.isop("]"):
                    raise CkError("esperava ',' ou ']'", self.pk()[2])
            self.eat_op("]")
            return ("vec", line, items)
        raise CkError(f"expressão inesperada: {v!r}", line)


ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "$": "$", "r": "\r", "0": "\0"}


def parse_str(raw, line):
    """Divide em partes: str literal ou nó de expressão (${...})."""
    parts, buf, i = [], [], 0
    while i < len(raw):
        c = raw[i]
        if c == "\\" and i + 1 < len(raw):
            buf.append(ESC.get(raw[i + 1], raw[i + 1]))
            i += 2
        elif c == "$" and raw[i + 1:i + 2] == "{":
            d, j = 1, i + 2
            while j < len(raw) and d:
                d += (raw[j] == "{") - (raw[j] == "}")
                j += 1
            if d:
                raise CkError("'${' sem '}'", line)
            if buf:
                parts.append("".join(buf))
                buf = []
            sub = Parser(lex(raw[i + 2:j - 1], line))
            parts.append(sub.expr())
            i = j
        else:
            buf.append(c)
            i += 1
    if buf or not parts:
        parts.append("".join(buf))
    return parts


# ───────────────────────── runtime C ─────────────────────────
RUNTIME = r'''
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <ctype.h>
#include <errno.h>
#include <limits.h>
#include <unistd.h>
static int ck_argc; static char **ck_argv;
static void ck_die(const char *m){ fflush(stdout); fprintf(stderr,"erro de execução: %s\n",m); exit(101); }
static void ck_die_idx(int64_t i,int64_t n){ fflush(stdout); fprintf(stderr,"erro de execução: índice %lld fora do vetor (tamanho %lld)\n",(long long)i,(long long)n); exit(101); }
static inline int64_t ck_add(int64_t a,int64_t b){ int64_t r; if(__builtin_expect(__builtin_add_overflow(a,b,&r),0)) ck_die("estouro de inteiro na soma"); return r; }
static inline int64_t ck_sub(int64_t a,int64_t b){ int64_t r; if(__builtin_expect(__builtin_sub_overflow(a,b,&r),0)) ck_die("estouro de inteiro na subtração"); return r; }
static inline int64_t ck_mul(int64_t a,int64_t b){ int64_t r; if(__builtin_expect(__builtin_mul_overflow(a,b,&r),0)) ck_die("estouro de inteiro na multiplicação"); return r; }
static inline int64_t ck_div(int64_t a,int64_t b){ if(b==0) ck_die("divisão por zero"); if(b==-1&&a==INT64_MIN) ck_die("estouro de inteiro na divisão"); return a/b; }
static inline int64_t ck_mod(int64_t a,int64_t b){ if(b==0) ck_die("módulo por zero"); if(b==-1) return 0; return a%b; }
static int64_t ck_ipow(int64_t b,int64_t e){ if(e<0) ck_die("expoente negativo em inteiros (use um número real)"); int64_t r=1; while(e){ if(e&1) r=ck_mul(r,b); e>>=1; if(e) b=ck_mul(b,b);} return r; }
static inline int64_t ck_abs(int64_t a){ if(a==INT64_MIN) ck_die("estouro de inteiro em abs"); return a<0?-a:a; }
static inline int64_t ck_neg(int64_t a){ return ck_sub(0,a); }
static inline int64_t ck_mini(int64_t a,int64_t b){ return a<b?a:b; }
static inline int64_t ck_maxi(int64_t a,int64_t b){ return a>b?a:b; }
static inline double ck_minf(double a,double b){ return a<b?a:b; }
static inline double ck_maxf(double a,double b){ return a>b?a:b; }
static int64_t ck_toint(double x){ if(!(x>=-9.2e18&&x<=9.2e18)) ck_die("real fora do intervalo de inteiro"); return (int64_t)x; }
static double ck_now(void){ struct timespec t; clock_gettime(CLOCK_MONOTONIC,&t); return t.tv_sec+t.tv_nsec*1e-9; }
static int64_t ck_arg_int(int64_t def){ if(ck_argc>1) return strtoll(ck_argv[1],NULL,10); return def; }
static void ck_fmt_float(char *b,double x){ snprintf(b,40,"%.15g",x); if(strspn(b,"-0123456789")==strlen(b)) strcat(b,".0"); }
typedef struct { int32_t rc; int32_t inpool; int32_t kind; } CkH;
enum { CK_KSTR, CK_KVINT, CK_KVFLOAT, CK_KVBOOL, CK_KVSTR };
#define CK_IMM 0x40000000
static CkH **ck_pool; static size_t ck_pool_n, ck_pool_cap;
static void ck_free_obj(CkH *h);
static inline void ck_pool_push(CkH *h){ if(ck_pool_n==ck_pool_cap){ ck_pool_cap=ck_pool_cap?ck_pool_cap*2:256; ck_pool=realloc(ck_pool,ck_pool_cap*sizeof *ck_pool); } h->inpool=1; ck_pool[ck_pool_n++]=h; }
static inline void ck_retain(CkH *h){ if(h) h->rc++; }
static inline void ck_release(CkH *h){ if(h && --h->rc==0 && !h->inpool) ck_free_obj(h); }
static inline void ck_ret_auto(CkH *h){ if(h && --h->rc==0 && !h->inpool) ck_pool_push(h); }
static void ck_drain(size_t m){ while(ck_pool_n>m){ CkH *h=ck_pool[--ck_pool_n]; h->inpool=0; if(h->rc==0) ck_free_obj(h); } }
#define CK_H(p) ((CkH*)(p)-1)
static inline void ck_rets(const char *p){ if(p) ck_retain(CK_H(p)); }
static inline void ck_rels(const char *p){ if(p) ck_release(CK_H(p)); }
static inline void ck_set_s(const char **v,const char *n){ ck_rets(n); ck_rels(*v); *v=n; }
#define CK_SETV(v,n) do{ __typeof__(v) _n=(n); ck_retain((CkH*)_n); ck_release((CkH*)(v)); (v)=_n; }while(0)
typedef struct { CkH h; void *d; int64_t n, cap; } CkVecG;
static void ck_free_obj(CkH *h){
  if(h->kind==CK_KVSTR){ CkVecG *v=(CkVecG*)h; const char **d=v->d; for(int64_t i=0;i<v->n;i++) ck_rels(d[i]); free(v->d); }
  else if(h->kind!=CK_KSTR){ free(((CkVecG*)h)->d); }
  free(h);
}
static char* ck_newstr(size_t n){ CkH *h=malloc(sizeof(CkH)+n+1); h->rc=0; h->inpool=0; h->kind=CK_KSTR; ck_pool_push(h); return (char*)(h+1); }
typedef struct { CkH h; char s[12]; } CkLit;
static CkLit ck_lt={{CK_IMM,0,CK_KSTR},"verdadeiro"}, ck_lf={{CK_IMM,0,CK_KSTR},"falso"}, ck_le={{CK_IMM,0,CK_KSTR},""};
static const char* ck_cat(const char*a,const char*b){ size_t la=strlen(a),lb=strlen(b); char*r=ck_newstr(la+lb); memcpy(r,a,la); memcpy(r+la,b,lb+1); return r; }
static const char* ck_s_int(int64_t x){ char*r=ck_newstr(24); snprintf(r,24,"%lld",(long long)x); return r; }
static const char* ck_s_float(double x){ char*r=ck_newstr(40); ck_fmt_float(r,x); return r; }
static const char* ck_s_bool(bool x){ return x?ck_lt.s:ck_lf.s; }
static const char* ck_s_str(const char*x){ return x; }
static void ck_p_int(int64_t x){ printf("%lld",(long long)x); }
static void ck_p_float(double x){ char b[40]; ck_fmt_float(b,x); fputs(b,stdout); }
static void ck_p_bool(bool x){ fputs(x?"verdadeiro":"falso",stdout); }
static void ck_p_str(const char*x){ fputs(x,stdout); }
static void ck_sp(void){ fputc(' ',stdout); }
static void ck_nl(void){ fputc('\n',stdout); }
#define CK_NOP(x) ((void)0)
#define CK_VEC(N,T,K,RT) \
typedef struct { CkH h; T *d; int64_t n, cap; } Vec_##N; \
static Vec_##N ck_empty_##N = {{CK_IMM,0,K}, NULL, 0, 0}; \
static Vec_##N* vec_##N##_alloc(int64_t n){ Vec_##N*a=malloc(sizeof *a); a->h.rc=0; a->h.inpool=0; a->h.kind=K; a->n=n; a->cap=n>4?n:4; a->d=malloc(sizeof(T)*a->cap); ck_pool_push(&a->h); return a; } \
static Vec_##N* vec_##N##_new(int64_t n,T v){ if(n<0) ck_die("tamanho de vetor negativo"); Vec_##N*a=vec_##N##_alloc(n); for(int64_t i=0;i<n;i++){ a->d[i]=v; RT(v); } return a; } \
static Vec_##N* vec_##N##_from(const T*s,int64_t n){ Vec_##N*a=vec_##N##_alloc(n); for(int64_t i=0;i<n;i++){ a->d[i]=s[i]; RT(s[i]); } return a; } \
static void vec_##N##_push(Vec_##N*a,T v){ if(a->h.rc>=CK_IMM) ck_die("vetor sem valor (use vetor(n, x))"); if(a->n==a->cap){ a->cap*=2; a->d=realloc(a->d,sizeof(T)*a->cap); } a->d[a->n++]=v; RT(v); } \
static inline T* vec_##N##_at(Vec_##N*a,int64_t i){ if(__builtin_expect((uint64_t)i>=(uint64_t)a->n,0)) ck_die_idx(i,a->n); return &a->d[i]; } \
static Vec_##N* vec_##N##_cat(Vec_##N*a,Vec_##N*b){ Vec_##N*r=vec_##N##_from(a->d,a->n); for(int64_t i=0;i<b->n;i++) vec_##N##_push(r,b->d[i]); return r; } \
static void ck_p_vec_##N(Vec_##N*a){ fputc('[',stdout); for(int64_t i=0;i<a->n;i++){ if(i) fputs(", ",stdout); ck_p_##N(a->d[i]); } fputc(']',stdout); }
CK_VEC(int,int64_t,CK_KVINT,CK_NOP)
CK_VEC(float,double,CK_KVFLOAT,CK_NOP)
CK_VEC(bool,bool,CK_KVBOOL,CK_NOP)
CK_VEC(str,const char*,CK_KVSTR,ck_rets)
static const char* ck_upper(const char*a){ size_t n=strlen(a); char*r=ck_newstr(n); for(size_t i=0;i<n;i++) r[i]=toupper((unsigned char)a[i]); r[n]=0; return r; }
static const char* ck_lower(const char*a){ size_t n=strlen(a); char*r=ck_newstr(n); for(size_t i=0;i<n;i++) r[i]=tolower((unsigned char)a[i]); r[n]=0; return r; }
static const char* ck_trim(const char*a){ size_t n=strlen(a),i=0; while(i<n&&isspace((unsigned char)a[i])) i++; while(n>i&&isspace((unsigned char)a[n-1])) n--; char*r=ck_newstr(n-i); memcpy(r,a+i,n-i); r[n-i]=0; return r; }
static bool ck_contains(const char*a,const char*b){ return strstr(a,b)!=NULL; }
static bool ck_starts(const char*a,const char*b){ return strncmp(a,b,strlen(b))==0; }
static bool ck_ends(const char*a,const char*b){ size_t la=strlen(a),lb=strlen(b); return lb<=la && memcmp(a+la-lb,b,lb)==0; }
static int64_t ck_find(const char*a,const char*b){ const char*p=strstr(a,b); return p?(int64_t)(p-a):-1; }
static const char* ck_slice(const char*a,int64_t i,int64_t j){ int64_t n=(int64_t)strlen(a); if(i<0||j<i||j>n) ck_die("fatia fora do texto"); char*r=ck_newstr(j-i); memcpy(r,a+i,j-i); r[j-i]=0; return r; }
static const char* ck_repeat(const char*a,int64_t k){ if(k<0) ck_die("repetir com número negativo"); size_t n=strlen(a); if(n&&(uint64_t)k>(SIZE_MAX/2)/n) ck_die("texto grande demais"); char*r=ck_newstr(n*k); for(int64_t i=0;i<k;i++) memcpy(r+i*n,a,n); r[n*k]=0; return r; }
static const char* ck_replace(const char*s,const char*a,const char*b){ size_t la=strlen(a); if(!la) return s; size_t lb=strlen(b),c=0; for(const char*p=s;(p=strstr(p,a));p+=la) c++; size_t ls=strlen(s); char*r=ck_newstr(ls+c*lb-c*la); char*o=r; const char*p=s,*q; while((q=strstr(p,a))){ memcpy(o,p,q-p); o+=q-p; memcpy(o,b,lb); o+=lb; p=q+la; } strcpy(o,p); return r; }
static Vec_str* ck_split(const char*s,const char*sep){ size_t ls=strlen(sep); if(!ls) ck_die("separador vazio em dividir"); Vec_str*v=vec_str_alloc(0); const char*p=s,*q; while((q=strstr(p,ls?sep:""))){ vec_str_push(v,ck_slice(p,0,q-p)); p=q+ls; } vec_str_push(v,ck_slice(p,0,strlen(p))); return v; }
static const char* ck_join(Vec_str*v,const char*sep){ size_t ls=strlen(sep),t=0; for(int64_t i=0;i<v->n;i++) t+=strlen(v->d[i])+(i?ls:0); char*r=ck_newstr(t),*o=r; for(int64_t i=0;i<v->n;i++){ if(i){ memcpy(o,sep,ls); o+=ls; } size_t l=strlen(v->d[i]); memcpy(o,v->d[i],l); o+=l; } *o=0; return r; }
static const char* ck_read_file(const char*path){ FILE*f=fopen(path,"rb"); if(!f){ fflush(stdout); fprintf(stderr,"erro de execução: não consegui abrir '%s'\n",path); exit(101);} fseek(f,0,SEEK_END); long n=ftell(f); fseek(f,0,SEEK_SET); if(n<0) n=0; char*r=ck_newstr(n); size_t got=fread(r,1,n,f); r[got]=0; fclose(f); return r; }
static void ck_write_file(const char*path,const char*t){ FILE*f=fopen(path,"wb"); if(!f){ fflush(stdout); fprintf(stderr,"erro de execução: não consegui escrever em '%s'\n",path); exit(101);} fputs(t,f); fclose(f); }
static bool ck_exists(const char*path){ return access(path,F_OK)==0; }
static const char* ck_input(const char*prompt){ fputs(prompt,stdout); fflush(stdout); char*l=NULL; size_t cap=0; ssize_t n=getline(&l,&cap,stdin); if(n<0){ free(l); return ck_le.s; } while(n>0&&(l[n-1]=='\n'||l[n-1]=='\r')) n--; char*r=ck_newstr(n); memcpy(r,l,n); r[n]=0; free(l); return r; }
static void ck_sleep(double s){ if(s<=0) return; struct timespec t={(time_t)s,(long)((s-(time_t)s)*1e9)}; nanosleep(&t,NULL); }
static double ck_unix(void){ struct timespec t; clock_gettime(CLOCK_REALTIME,&t); return t.tv_sec+t.tv_nsec*1e-9; }
static int64_t ck_s_to_int(const char*s){ char*e; errno=0; long long v=strtoll(s,&e,10); if(e==s||*e||errno){ fflush(stdout); fprintf(stderr,"erro de execução: '%s' não é um inteiro\n",s); exit(101);} return v; }
static double ck_s_to_float(const char*s){ char*e; double v=strtod(s,&e); if(e==s||*e){ fflush(stdout); fprintf(stderr,"erro de execução: '%s' não é um número\n",s); exit(101);} return v; }
'''

CT = {"int": "int64_t", "float": "double", "bool": "bool", "str": "const char*", "none": "void"}
PT = {"int": "inteiro", "float": "real", "bool": "lógico", "str": "texto", "none": "nada", "?": "?"}


def ctype(t):
    return f"Vec_{t[1]}*" if isinstance(t, tuple) else CT[t]


def tname(t):
    return f"vetor de {PT[t[1]]}" if isinstance(t, tuple) else PT[t]


def mangle(n):
    return "".join(c if (c.isascii() and (c.isalnum() or c == "_")) else f"_u{ord(c):x}_" for c in n)


def cstr(s):
    o = ['"']
    for b in s.encode():
        if b == 34: o.append('\\"')
        elif b == 92: o.append("\\\\")
        elif b == 10: o.append("\\n")
        elif b == 9: o.append("\\t")
        elif 32 <= b < 127 and b != 63: o.append(chr(b))
        else: o.append("\\%03o" % b)
    o.append('"')
    return "".join(o)


NUM = ("int", "float")


def is_heap_t(t):
    return isinstance(t, tuple) or t == "str"


def is_heap_c(ct):
    return ct == "const char*" or ct.startswith("Vec_")


def default_c(ct):
    if ct == "const char*": return "ck_le.s"
    if ct.startswith("Vec_"): return f"&ck_empty_{ct[4:-1]}"
    return "0"


def rel_c(name, ct):
    return f"ck_rels({name});" if ct == "const char*" else f"ck_release((CkH*){name});"


def ret_c(name, ct):
    return f"ck_rets({name});" if ct == "const char*" else f"ck_retain((CkH*){name});"


def hdr_c(t, x):
    return f"CK_H({x})" if t == "str" else f"(CkH*)({x})"


class Ctx:
    def __init__(self, infer, inst=None):
        self.infer, self.inst = infer, inst
        self.env, self.decls, self.lines = {}, {}, []
        self.rets, self.tmp, self.ind, self.loops = [], 0, 1, 0
        self.heap, self.allocs, self.held, self.params = False, False, [], []

    def emit(self, s):
        self.lines.append("  " * self.ind + s)

    def new_tmp(self):
        self.tmp += 1
        return f"t{self.tmp}"


class Inst:
    def __init__(self, cname, argt):
        self.cname, self.argt, self.ret = cname, argt, None


class Compiler:
    def __init__(self, prog):
        self.fns = {s[2]: s for s in prog if s[0] == "fn"}
        self.top = [s for s in prog if s[0] != "fn"]
        self.insts, self.protos, self.funcs = {}, [], []
        self.lits = []

    # ── geração principal ──
    def compile(self):
        c0 = Ctx(True)
        self.block(self.top, c0)
        c = Ctx(False)
        c.heap = c0.allocs or any(is_heap_c(t) for t in c0.decls.values())
        self.block(self.top, c)
        body = "\n".join(self.decl_lines(c) + c.lines)
        fim = [f"  {rel_c(n, t)}" for n, t in c.decls.items() if is_heap_c(t)] + ["  ck_drain(0);"] if c.heap else []
        main = ("int main(int argc,char**argv){\n  ck_argc=argc; ck_argv=argv;\n" + body + "\n" +
                "\n".join(fim) + "\n  fflush(stdout);\n  return 0;\n}\n")
        lits = "\n".join(f"static struct {{ CkH h; char s[{n}]; }} {nm} = {{{{CK_IMM,0,CK_KSTR}}, {cs}}};"
                         for nm, n, cs in self.lits)
        return RUNTIME + lits + "\n" + "\n".join(self.protos) + "\n" + "\n".join(self.funcs) + "\n" + main

    def decl_lines(self, c):
        out = ["  size_t pm = ck_pool_n;"] if c.heap else []
        return out + [f"  {t} {n} = {default_c(t)};" for n, t in c.decls.items()]

    def lit(self, text):
        for nm, n, cs in self.lits:
            if cs == cstr(text):
                return nm + ".s"
        nm = f"L{len(self.lits)}"
        self.lits.append((nm, len(text.encode()) + 1, cstr(text)))
        return nm + ".s"

    def release_all(self, c):
        c.emit("/*@REL@*/")  # expandido no fim, quando todas as variáveis são conhecidas

    def expand_rel(self, c):
        out = []
        for ln in c.lines:
            if ln.strip() == "/*@REL@*/":
                ind = ln[:len(ln) - len(ln.lstrip())]
                for nm, ct in c.params:
                    out.append(ind + rel_c(nm, ct))
                for nm, ct in c.decls.items():
                    if is_heap_c(ct):
                        out.append(ind + rel_c(nm, ct))
                out.append(ind + "ck_drain(pm);")
            else:
                out.append(ln)
        c.lines = out

    def emit_return(self, c, code):
        if not c.heap:
            c.emit(f"return {code};" if code is not None else "return;")
            return
        rt = c.inst.ret
        c.emit("{")
        c.ind += 1
        if code is not None:
            c.emit(f"{ctype(rt)} _r = {code};")
            if is_heap_t(rt):
                c.emit(f"ck_retain({hdr_c(rt, '_r')});")
        for h in c.held:
            c.emit(f"ck_release((CkH*){h});")
        self.release_all(c)
        if code is not None and is_heap_t(rt):
            c.emit(f"ck_ret_auto({hdr_c(rt, '_r')});")
        c.emit("return _r;" if code is not None else "return;")
        c.ind -= 1
        c.emit("}")

    # ── conversões ──
    def conv(self, code, ft, tt, line):
        if ft == tt or ft == "?" or tt == "?":
            return code
        if ft == "int" and tt == "float":
            return f"((double)({code}))"
        raise CkError(f"esperava {tname(tt)}, mas é {tname(ft)}", line)

    def unify(self, a, b, line, what):
        if a == b: return a
        if a == "?": return b
        if b == "?": return a
        if {a, b} == {"int", "float"}: return "float"
        raise CkError(f"{what}: tipos incompatíveis ({tname(a)} e {tname(b)})", line)

    # ── instâncias de função ──
    def instance(self, name, argt, line):
        key = (name, argt)
        if key in self.insts:
            return self.insts[key]
        fd = self.fns[name]
        if len(fd[3]) != len(argt):
            raise CkError(f"'{name}' espera {len(fd[3])} argumento(s), recebeu {len(argt)}", line)
        I = Inst(f"f_{mangle(name)}_{len(self.insts)}", argt)
        self.insts[key] = I
        # passo 1: descobrir o tipo de retorno
        c1 = Ctx(True, I)
        for p, t in zip(fd[3], argt):
            c1.env[p] = t
        self.block(fd[4], c1)
        known = [t for t in c1.rets if t != "?"]
        if not known:
            if any(t == "?" for t in c1.rets):
                raise CkError(f"não consegui inferir o tipo de retorno de '{name}' "
                              "(recursão sem caso base com tipo conhecido)", fd[1])
            I.ret = "none"
        else:
            r = known[0]
            if r == "none" and any(t != "none" for t in known) or r != "none" and "none" in known:
                raise CkError(f"'{name}' mistura 'retorna' com e sem valor", fd[1])
            for t in known[1:]:
                r = self.unify(r, t, fd[1], f"retornos de '{name}'")
            I.ret = r
        params = ", ".join(f"{ctype(t)} v_{mangle(p)}" for p, t in zip(fd[3], argt)) or "void"
        sig = f"static {ctype(I.ret)} {I.cname}({params})"
        self.protos.append(sig + ";")
        # passo 2: gerar código
        c2 = Ctx(False, I)
        c2.heap = (c1.allocs or any(is_heap_t(t) for t in argt) or is_heap_t(I.ret)
                   or any(is_heap_c(t) for t in c1.decls.values()))
        for p, t in zip(fd[3], argt):
            c2.env[p] = t
            if is_heap_t(t):
                c2.params.append((f"v_{mangle(p)}", ctype(t)))
                c2.emit(ret_c(f"v_{mangle(p)}", ctype(t)))
        self.block(fd[4], c2)
        tail = []
        if I.ret == "none":
            if c2.heap:
                self.release_all(c2)
        else:
            tail = ['  ck_die("função terminou sem retornar valor");']
        self.expand_rel(c2)
        self.funcs.append(sig + " {\n" + "\n".join(self.decl_lines(c2) + c2.lines + tail) + "\n}\n")
        return I

    # ── comandos ──
    def block(self, stmts, c):
        for s in stmts:
            self.stmt(s, c)

    def var(self, name, t, c, line):
        """Garante a variável (içada ao topo da função), com tipo estável."""
        old = c.env.get(name)
        if old is None or old == "?":
            if t == "?" and not c.infer:
                raise CkError(f"não consegui inferir o tipo de '{name}'", line)
            if t == "none":
                raise CkError("expressão sem valor não pode ser guardada", line)
            c.env[name] = t
            if name not in c.decls:
                c.decls["v_" + mangle(name)] = ctype(t if t != "?" else "int")
        return c.env[name]

    def stmt(self, s, c):
        self.stmt1(s, c)
        if c.heap and s[0] in ("assign", "expr"):
            c.emit("ck_drain(pm);")

    def stmt1(self, s, c):
        k, line = s[0], s[1]
        if k == "assign":
            tgt, val = s[2], s[3]
            vc, vt = self.ex(val, c)
            if tgt[0] == "id":
                name = tgt[2]
                if name in self.fns:
                    raise CkError(f"'{name}' já é uma função", line)
                t = self.var(name, vt, c, line)
                v = f"v_{mangle(name)}"
                val = self.conv(vc, vt, t, line)
                if t == "str":
                    c.emit(f"ck_set_s(&{v}, {val});")
                elif is_heap_t(t):
                    c.emit(f"CK_SETV({v}, {val});")
                else:
                    c.emit(f"{v} = {val};")
            else:
                bc, bt = self.ex(tgt[2], c)
                ic, it = self.ex(tgt[3], c)
                if not isinstance(bt, tuple):
                    raise CkError("só vetores podem ser indexados", line)
                if it not in ("int", "?"):
                    raise CkError("índice precisa ser inteiro", line)
                val = self.conv(vc, vt, bt[1], line)
                if bt[1] == "str":
                    c.emit(f"ck_set_s(vec_str_at({bc}, {ic}), {val});")
                else:
                    c.emit(f"*vec_{bt[1]}_at({bc}, {ic}) = {val};")
        elif k == "expr":
            code, t = self.ex(s[2], c)
            c.emit(f"{code};" if t == "none" else f"(void)({code});")
        elif k == "if":
            for n, (cond, body) in enumerate(s[2]):
                cc, ct = self.ex(cond, c)
                if ct not in ("bool", "?"):
                    raise CkError(f"condição precisa ser lógica, é {tname(ct)}", cond[1])
                c.emit(("if" if n == 0 else "} else if") + f" ({cc}) {{")
                c.ind += 1
                self.block(body, c)
                c.ind -= 1
            if s[3] is not None:
                c.emit("} else {")
                c.ind += 1
                self.block(s[3], c)
                c.ind -= 1
            c.emit("}")
        elif k == "while":
            cc, ct = self.ex(s[2], c)
            if ct not in ("bool", "?"):
                raise CkError(f"condição precisa ser lógica, é {tname(ct)}", line)
            c.emit(f"while ({cc}) {{")
            c.ind += 1; c.loops += 1
            self.block(s[3], c)
            c.ind -= 1; c.loops -= 1
            c.emit("}")
        elif k == "for":
            self.for_stmt(s, c)
        elif k == "ret":
            if c.inst is None:
                raise CkError("'retorna' fora de função", line)
            if s[2] is None:
                c.rets.append("none")
                if not c.infer:
                    self.emit_return(c, None)
            else:
                vc, vt = self.ex(s[2], c)
                c.rets.append(vt)
                if not c.infer:
                    self.emit_return(c, self.conv(vc, vt, c.inst.ret, line))
        elif k in ("parar", "continuar"):
            if c.loops == 0:
                raise CkError(f"'{k}' fora de laço", line)
            c.emit("break;" if k == "parar" else "continue;")

    def for_stmt(self, s, c):
        line, var, it, body = s[1], s[2], s[3], s[4]
        if it[0] == "call" and it[2] == "intervalo":
            args = [self.ex(a, c) for a in it[3]]
            if not 1 <= len(args) <= 3:
                raise CkError("intervalo(fim) | intervalo(ini, fim) | intervalo(ini, fim, passo)", line)
            for _, t in args:
                if t not in ("int", "?"):
                    raise CkError("intervalo só aceita inteiros", line)
            self.var(var, "int", c, line)
            v = f"v_{mangle(var)}"
            a, b, st = c.new_tmp(), c.new_tmp(), c.new_tmp()
            ini, fim, passo = ("0", args[0][0], "1") if len(args) == 1 else \
                (args[0][0], args[1][0], args[2][0] if len(args) == 3 else "1")
            c.emit(f"{{ int64_t {a} = {ini}, {b} = {fim}, {st} = {passo};")
            c.emit(f"  if ({st} == 0) ck_die(\"passo do intervalo não pode ser zero\");")
            c.emit(f"  for ({v} = {a}; {st} > 0 ? {v} < {b} : {v} > {b}; {v} = ck_add({v}, {st})) {{")
        else:
            vc, vt = self.ex(it, c)
            if not isinstance(vt, tuple):
                raise CkError(f"'para' precisa de intervalo(...) ou vetor, recebeu {tname(vt)}", line)
            self.var(var, vt[1], c, line)
            v = f"v_{mangle(var)}"
            a, i = c.new_tmp(), c.new_tmp()
            c.emit(f"{{ Vec_{vt[1]} *{a} = {vc}; ck_retain((CkH*){a});")
            c.held.append(a)
            c.emit(f"  for (int64_t {i} = 0; {i} < {a}->n; {i}++) {{")
            c.emit(f"    ck_set_s(&{v}, {a}->d[{i}]);" if vt[1] == "str" else f"    {v} = {a}->d[{i}];")
        held = c.held[-1] if (not (it[0] == "call" and it[2] == "intervalo")) else None
        c.ind += 2; c.loops += 1
        self.block(body, c)
        c.ind -= 2; c.loops -= 1
        c.emit("  }")
        if held:
            c.held.pop()
            c.emit(f"  ck_release((CkH*){held});")
        c.emit("}")

    # ── expressões ──
    def ex(self, n, c):
        k, line = n[0], n[1]
        if k == "num":
            t = n[2]
            return (t if ("." in t or "e" in t.lower()) else f"INT64_C({t})", "float" if ("." in t or "e" in t.lower()) else "int")
        if k == "bool":
            return ("true" if n[2] else "false", "bool")
        if k == "str":
            return self.str_expr(n[2], c, line)
        if k == "id":
            if n[2] not in c.env:
                raise CkError(f"variável '{n[2]}' não definida", line)
            return (f"v_{mangle(n[2])}", c.env[n[2]])
        if k == "vec":
            if not n[2]:
                raise CkError("vetor vazio '[]' não tem tipo; use vetor(0, valor) ou [x] com um elemento", line)
            items = [self.ex(e, c) for e in n[2]]
            et = items[0][1]
            for _, t in items[1:]:
                et = self.unify(et, t, line, "elementos do vetor")
            if isinstance(et, tuple) or et in ("none", "?"):
                raise CkError("vetor de vetores ainda não é suportado", line)
            cs = ", ".join(self.conv(code, t, et, line) for code, t in items)
            c.allocs = True
            return (f"vec_{et}_from(({CT[et]}[]){{{cs}}}, {len(items)})", ("vec", et))
        if k == "idx":
            bc, bt = self.ex(n[2], c)
            ic, it = self.ex(n[3], c)
            if not isinstance(bt, tuple):
                raise CkError(f"só vetores podem ser indexados (é {tname(bt)})", line)
            if it not in ("int", "?"):
                raise CkError("índice precisa ser inteiro", line)
            return (f"(*vec_{bt[1]}_at({bc}, {ic}))", bt[1])
        if k == "un":
            ec, et = self.ex(n[3], c)
            if n[2] == "nao":
                if et not in ("bool", "?"):
                    raise CkError("'nao' precisa de valor lógico", line)
                return (f"(!{ec})", "bool")
            if et == "int": return (f"ck_neg({ec})", "int")
            if et == "float": return (f"(-{ec})", "float")
            if et == "?": return (ec, "?")
            raise CkError(f"não dá para negar {tname(et)}", line)
        if k == "bin":
            return self.binop(n, c)
        if k == "call":
            return self.call(n, c)
        raise CkError(f"nó desconhecido {k}", line)

    def str_expr(self, parts, c, line):
        codes = []
        for p in parts:
            if isinstance(p, str):
                codes.append(self.lit(p))
            else:
                pc, pt = self.ex(p, c)
                if isinstance(pt, tuple) or pt in ("none",):
                    raise CkError("vetores não entram em '${}' ainda; use mostra(v)", line)
                if pt not in ("str", "?"):
                    c.allocs = True
                codes.append(pc if pt in ("str", "?") else f"ck_s_{pt}({pc})")
        if len(codes) > 1:
            c.allocs = True
        out = codes[0]
        for x in codes[1:]:
            out = f"ck_cat({out}, {x})"
        return (out, "str")

    def binop(self, n, c):
        line, op = n[1], n[2]
        lc, lt = self.ex(n[3], c)
        rc, rt = self.ex(n[4], c)
        cmp_ = op in ("==", "!=", "<", ">", "<=", ">=")
        if lt == "?" and rt == "?":
            return ("0", "bool" if (cmp_ or op in ("e", "ou")) else "?")
        if lt == "?": lt = rt
        if rt == "?": rt = lt
        if op in ("e", "ou"):
            if lt != "bool" or rt != "bool":
                raise CkError(f"'{op}' precisa de valores lógicos", line)
            return (f"({lc} {'&&' if op == 'e' else '||'} {rc})", "bool")
        if isinstance(lt, tuple) or isinstance(rt, tuple):
            if op == "+" and lt == rt:
                c.allocs = True
                return (f"vec_{lt[1]}_cat({lc}, {rc})", lt)
            raise CkError(f"operador '{op}' não vale para vetores aqui (só '+' entre vetores iguais)", line)
        if lt == "str" and rt == "str":
            if op == "+":
                c.allocs = True
                return (f"ck_cat({lc}, {rc})", "str")
            if cmp_: return (f"(strcmp({lc}, {rc}) {op} 0)", "bool")
        if lt == "bool" and rt == "bool" and op in ("==", "!="):
            return (f"({lc} {op} {rc})", "bool")
        if lt in NUM and rt in NUM:
            both_int = lt == rt == "int"
            if cmp_:
                return (f"({lc} {op} {rc})", "bool")  # C promove int->double
            lf = self.conv(lc, lt, "float", line)
            rf = self.conv(rc, rt, "float", line)
            if op in ("+", "-", "*"):
                if both_int:
                    return (f"ck_{ {'+': 'add', '-': 'sub', '*': 'mul'}[op] }({lc}, {rc})", "int")
                return (f"({lf} {op} {rf})", "float")
            if op == "/":
                return (f"({lf} / {rf})", "float")
            if op == "%":
                return (f"ck_mod({lc}, {rc})", "int") if both_int else (f"fmod({lf}, {rf})", "float")
            if op == "**":
                return (f"ck_ipow({lc}, {rc})", "int") if both_int else (f"pow({lf}, {rf})", "float")
        raise CkError(f"operador '{op}' não vale entre {tname(lt)} e {tname(rt)}", line)

    def call(self, n, c):
        line, name, argn = n[1], n[2], n[3]
        if name in self.fns:
            args = [self.ex(a, c) for a in argn]
            I = self.insts.get((name, tuple(t for _, t in args))) or \
                self.instance(name, tuple(t for _, t in args), line)
            if I.ret and is_heap_t(I.ret):
                c.allocs = True
            return (f"{I.cname}({', '.join(a for a, _ in args)})", I.ret if I.ret else "?")
        args = [self.ex(a, c) for a in argn]
        ts = [t for _, t in args]
        cs = [a for a, _ in args]

        def need(cnt):
            if len(args) != cnt:
                raise CkError(f"'{name}' espera {cnt} argumento(s)", line)

        def num(i):
            if ts[i] not in NUM and ts[i] != "?":
                raise CkError(f"'{name}' precisa de número", line)
            return self.conv(cs[i], ts[i], "float", line)

        if name == "mostra":
            parts = []
            for i, (code, t) in enumerate(args):
                if i: parts.append("ck_sp()")
                if isinstance(t, tuple): parts.append(f"ck_p_vec_{t[1]}({code})")
                elif t == "none": raise CkError("não dá para mostrar 'nada'", line)
                else: parts.append(f"ck_p_{t if t != '?' else 'int'}({code})")
            parts.append("ck_nl()")
            return ("(" + ", ".join(parts) + ")", "none")
        if name == "tamanho":
            need(1)
            if isinstance(ts[0], tuple): return (f"({cs[0]})->n", "int")
            if ts[0] == "str": return (f"((int64_t)strlen({cs[0]}))", "int")
            raise CkError("tamanho() precisa de vetor ou texto", line)
        if name == "adicionar":
            need(2)
            if not isinstance(ts[0], tuple):
                raise CkError("adicionar(vetor, valor)", line)
            return (f"vec_{ts[0][1]}_push({cs[0]}, {self.conv(cs[1], ts[1], ts[0][1], line)})", "none")
        if name == "vetor":
            need(2)
            if ts[0] not in ("int", "?") or ts[1] in ("none", "?") or isinstance(ts[1], tuple):
                raise CkError("vetor(tamanho_inteiro, valor_simples)", line)
            c.allocs = True
            return (f"vec_{ts[1]}_new({cs[0]}, {cs[1]})", ("vec", ts[1]))
        if name == "agora":
            need(0); return ("ck_now()", "float")
        if name == "argumento":
            need(1)
            if ts[0] != "int": raise CkError("argumento(padrao_inteiro)", line)
            return (f"ck_arg_int({cs[0]})", "int")
        if name == "raiz": need(1); return (f"sqrt({num(0)})", "float")
        if name in ("seno", "cosseno", "exp", "log"):
            need(1)
            return (f"{ {'seno': 'sin', 'cosseno': 'cos', 'exp': 'exp', 'log': 'log'}[name] }({num(0)})", "float")
        if name == "abs":
            need(1)
            return (f"ck_abs({cs[0]})", "int") if ts[0] == "int" else (f"fabs({num(0)})", "float")
        if name in ("minimo", "maximo"):
            need(2)
            if ts[0] == ts[1] == "int":
                return (f"ck_{'mini' if name == 'minimo' else 'maxi'}({cs[0]}, {cs[1]})", "int")
            return (f"ck_{'minf' if name == 'minimo' else 'maxf'}({num(0)}, {num(1)})", "float")
        if name == "inteiro" and len(ts) == 1 and ts[0] == "str":
            return (f"ck_s_to_int({cs[0]})", "int")
        if name == "real" and len(ts) == 1 and ts[0] == "str":
            return (f"ck_s_to_float({cs[0]})", "float")
        if name == "inteiro":
            need(1)
            return (cs[0], "int") if ts[0] == "int" else (f"ck_toint({num(0)})", "int")
        if name == "real": need(1); return (num(0), "float")
        if name == "texto":
            need(1)
            if isinstance(ts[0], tuple) or ts[0] == "none":
                raise CkError("texto() não aceita vetor", line)
            c.allocs = c.allocs or ts[0] != "str"
            return (cs[0] if ts[0] == "str" else f"ck_s_{ts[0]}({cs[0]})", "str")
        if name == "div":
            need(2)
            if ts[0] != "int" or ts[1] != "int": raise CkError("div(inteiro, inteiro)", line)
            return (f"ck_div({cs[0]}, {cs[1]})", "int")
        # ── módulos portados: texto, arquivo, tempo, matemática, entrada ──
        def txt(*idx):
            for i in idx:
                if ts[i] != "str":
                    raise CkError(f"'{name}' precisa de texto no argumento {i + 1}", line)

        TXT1 = {"maiusculas": "ck_upper", "minusculas": "ck_lower", "aparar": "ck_trim",
                "ler_arquivo": "ck_read_file"}
        TXT2B = {"contem": "ck_contains", "comeca_com": "ck_starts", "termina_com": "ck_ends"}
        if name in TXT1:
            need(1); txt(0); c.allocs = True
            return (f"{TXT1[name]}({cs[0]})", "str")
        if name in TXT2B:
            need(2); txt(0, 1)
            return (f"{TXT2B[name]}({cs[0]}, {cs[1]})", "bool")
        if name == "posicao":
            need(2); txt(0, 1)
            return (f"ck_find({cs[0]}, {cs[1]})", "int")
        if name == "fatia":
            need(3); txt(0)
            if ts[1] != "int" or ts[2] != "int": raise CkError("fatia(texto, inicio, fim) com inteiros", line)
            c.allocs = True
            return (f"ck_slice({cs[0]}, {cs[1]}, {cs[2]})", "str")
        if name == "repetir":
            need(2); txt(0)
            if ts[1] != "int": raise CkError("repetir(texto, vezes_inteiro)", line)
            c.allocs = True
            return (f"ck_repeat({cs[0]}, {cs[1]})", "str")
        if name == "substituir":
            need(3); txt(0, 1, 2); c.allocs = True
            return (f"ck_replace({cs[0]}, {cs[1]}, {cs[2]})", "str")
        if name == "dividir":
            need(2); txt(0, 1); c.allocs = True
            return (f"ck_split({cs[0]}, {cs[1]})", ("vec", "str"))
        if name == "juntar":
            need(2)
            if ts[0] != ("vec", "str"): raise CkError("juntar(vetor_de_textos, separador)", line)
            txt(1); c.allocs = True
            return (f"ck_join({cs[0]}, {cs[1]})", "str")
        if name == "escrever_arquivo":
            need(2); txt(0, 1)
            return (f"ck_write_file({cs[0]}, {cs[1]})", "none")
        if name == "existe_arquivo":
            need(1); txt(0)
            return (f"ck_exists({cs[0]})", "bool")
        if name == "entrada":
            if len(args) > 1: raise CkError("entrada(pergunta opcional)", line)
            c.allocs = True
            if args: txt(0)
            return (f"ck_input({cs[0] if args else self.lit('')})", "str")
        if name == "dormir":
            need(1)
            return (f"ck_sleep({num(0)})", "none")
        if name == "agora_unix":
            need(0); return ("ck_unix()", "float")
        if name == "pi":
            need(0); return ("3.14159265358979323846", "float")
        if name in ("piso", "teto", "arredondar"):
            need(1)
            fn = {"piso": "floor", "teto": "ceil", "arredondar": "round"}[name]
            return (f"ck_toint({fn}({num(0)}))", "int")
        if name == "potencia":
            need(2); return (f"pow({num(0)}, {num(1)})", "float")
        if name == "intervalo":
            raise CkError("intervalo(...) só existe dentro de 'para'", line)
        raise CkError(f"função '{name}' não definida", line)


# ───────────────────────── CLI ─────────────────────────
def compilar(src):
    """Texto CookieScript -> código C. Levanta CkError se algo estiver errado."""
    return Compiler(Parser(lex(src)).program()).compile()


def to_c(path):
    src = open(path, encoding="utf-8").read()
    try:
        return compilar(src)
    except CkError as e:
        print(f"{path}:{e.line}: erro: {e.msg}", file=sys.stderr)
        sys.exit(1)


def build(path, out, rapido=False, keep_c=None, sanitizar=False):
    gerar_binario(to_c(path), out, rapido, keep_c, sanitizar)


def gerar_binario(code, out, rapido=False, keep_c=None, sanitizar=False):
    cc = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not cc:
        print("erro: preciso de gcc ou clang instalado para gerar o binário", file=sys.stderr)
        sys.exit(2)
    d = tempfile.mkdtemp(prefix="cookiec_")
    cfile = keep_c or os.path.join(d, "prog.c")
    open(cfile, "w", encoding="utf-8").write(code)
    flags = ["-O3", "-march=native"] if rapido else ["-O2"]
    if sanitizar:
        flags = ["-O1", "-g", "-fsanitize=address,undefined", "-fno-omit-frame-pointer"]
    r = subprocess.run([cc, *flags, "-w", "-o", out, cfile, "-lm"], capture_output=True, text=True)
    shutil.rmtree(d, ignore_errors=True)
    if r.returncode:
        print("erro interno do compilador C (bug do cookiec):\n" + r.stderr, file=sys.stderr)
        sys.exit(3)


def main(argv):
    if len(argv) < 3 or argv[1] not in ("build", "run", "c"):
        print(__doc__)
        return 1
    cmd, path = argv[1], argv[2]
    rest = argv[3:]
    prog_args = []
    if "--" in rest:
        k = rest.index("--")
        rest, prog_args = rest[:k], rest[k + 1:]
    rapido = "--rapido" in rest
    san = "--sanitizar" in rest
    if cmd == "c":
        print(to_c(path))
        return 0
    if cmd == "build":
        out = rest[rest.index("-o") + 1] if "-o" in rest else os.path.splitext(path)[0]
        build(path, out, rapido, sanitizar=san)
        print(f"binário nativo: {out}")
        return 0
    d = tempfile.mkdtemp(prefix="cookiec_run_")
    exe = os.path.join(d, "prog")
    try:
        build(path, exe, rapido, sanitizar=san)
        return subprocess.run([exe, *prog_args]).returncode
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
