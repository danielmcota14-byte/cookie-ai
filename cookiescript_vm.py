import os
import subprocess
import sys
import hashlib
import json
import urllib.request
import urllib.error
import urllib.parse
import ssl
import re
from typing import Any, Callable, Dict, List

# Importar novos módulos
from cookiescript4 import DatabaseOps
from cookiescript5 import MathOps
from cookiescript6 import TimeOps
from cookiescript8 import StringOps, JsonOps, EncodingOps
from cookiescript9 import XMLOps
from cookiescript10 import LoggingOps
from cookiescript11 import SystemOps
from cookiescript12 import HTMLOps
from cookiescript13 import WebServiceOps

class FileSystemOps:
    def escrever_arquivo(self, caminho: str, conteudo: str = '', modo: str = 'w') -> str:
        """Escreve conteúdo em um arquivo
        modo: 'w' para sobrescrever, 'a' para adicionar ao final
        """
        caminho = os.path.expandvars(caminho)
        pasta = os.path.dirname(caminho)
        if pasta and not os.path.exists(pasta):
            os.makedirs(pasta, exist_ok=True)

        # Validar modo
        if modo not in ['w', 'a']:
            modo = 'w'

        with open(caminho, modo, encoding='utf-8') as f:
            f.write(str(conteudo))
        return caminho

    def ler_arquivo(self, caminho: str) -> str:
        caminho = os.path.expandvars(caminho)
        with open(caminho, 'r', encoding='utf-8') as f:
            return f.read()

    def deletar_arquivo(self, caminho: str) -> bool:
        caminho = os.path.expandvars(caminho)
        if os.path.exists(caminho):
            os.remove(caminho)
            return True
        return False

class NetworkWebOps:
    def http_request(self, url: str, metodo: str = 'GET', dados: Any = None, headers: Dict[str, str] = None) -> Dict[str, Any]:
        metodo = metodo.upper()
        data = None
        if dados is not None:
            data = json.dumps(dados).encode('utf-8')
        headers = headers or {}
        if data is not None:
            headers.setdefault('Content-Type', 'application/json')

        request = urllib.request.Request(url, data=data, headers=headers, method=metodo)
        context = ssl.create_default_context()
        try:
            with urllib.request.urlopen(request, context=context, timeout=15) as response:
                body = response.read().decode('utf-8', errors='ignore')
                return {
                    'status': response.status,
                    'headers': dict(response.getheaders()),
                    'body': body
                }
        except urllib.error.HTTPError as err:
            return {'status': err.code, 'error': err.reason}
        except Exception as err:
            return {'error': str(err)}

    def websocket_client(self, url: str, on_message_callback: str = None) -> str:
        return f'websocket_client não implementado neste demo: {url}'

class CryptoOps:
    def hash_sha256(self, dados: str) -> str:
        return hashlib.sha256(dados.encode('utf-8')).hexdigest()

class PythonProxyModule:
    """Proxy de módulo Python carregado dinamicamente."""

    def __init__(self, module: Any):
        self._module = module

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._module, name, None)
        if callable(attr):
            def wrapper(*args, **kwargs):
                return attr(*args, **kwargs)
            return wrapper
        return attr

class CookieScriptError(Exception):
    """Erro de execução do CookieScript, com o número da linha e o texto dela."""

    def __init__(self, linha: int, texto: str, causa: Exception):
        self.linha, self.texto_linha, self.causa = linha, texto.strip(), causa
        super().__init__(f"linha {linha}: {causa}\n    {texto.strip()}")


class PythonPackageOps:
    """Operações para instalar e verificar pacotes Python via pip."""

    def __init__(self, vm: 'CookieScriptVM' = None):
        self.vm = vm

    def instalar_pacote(self, nome: str, versao: str = '', atualizar: bool = False) -> Dict[str, Any]:
        pacote = f"{nome}=={versao}" if versao else nome
        comando = [sys.executable, '-m', 'pip', 'install', pacote]
        if atualizar:
            comando.append('--upgrade')
        try:
            resultado = subprocess.run(comando, capture_output=True, text=True, timeout=600)
            saida = resultado.stdout + resultado.stderr
            if resultado.returncode == 0:
                return {'sucesso': True, 'pacote': pacote, 'saida': saida}
            return {'sucesso': False, 'pacote': pacote, 'erro': saida}
        except Exception as e:
            return {'sucesso': False, 'pacote': pacote, 'erro': str(e)}

    def instalar_pacotes(self, pacotes: list) -> Dict[str, Any]:
        if not isinstance(pacotes, list):
            return {'sucesso': False, 'erro': 'Lista de pacotes esperada'}
        resultados = []
        for item in pacotes:
            if isinstance(item, dict):
                nome = item.get('nome')
                versao = item.get('versao', '')
                atualizar = item.get('atualizar', False)
            else:
                nome = str(item)
                versao = ''
                atualizar = False
            resultados.append(self.instalar_pacote(nome, versao, atualizar))
        return {'sucesso': True, 'resultados': resultados}

    def verificar_pacote(self, nome: str) -> bool:
        try:
            import importlib.util
            spec = importlib.util.find_spec(nome)
            return spec is not None
        except Exception:
            return False

    def importar_modulo(self, nome: str, alias: str = None) -> Dict[str, Any]:
        alias = alias or nome
        try:
            import importlib
            modulo = importlib.import_module(nome)
            proxy = PythonProxyModule(modulo)
            if self.vm:
                self.vm.registrar_modulo(alias, proxy)
            return {'sucesso': True, 'modulo': nome, 'alias': alias}
        except Exception as e:
            return {'sucesso': False, 'modulo': nome, 'erro': str(e)}

    def listar_pacotes_instalados(self) -> Any:
        try:
            resultado = subprocess.run([sys.executable, '-m', 'pip', 'list', '--format=json'], capture_output=True, text=True, timeout=60)
            if resultado.returncode != 0:
                return {'sucesso': False, 'erro': resultado.stderr}
            import json as _json
            return _json.loads(resultado.stdout)
        except Exception as e:
            return {'sucesso': False, 'erro': str(e)}

class TypeSystem:
    """Sistema de tipos para CookieScript"""

    # Definições de tipos
    TYPES = {
        'int': int,
        'float': float,
        'str': str,
        'bool': bool,
        'list': list,
        'dict': dict,
        'none': type(None)
    }

    @staticmethod
    def get_type_name(value: Any) -> str:
        """Retorna o nome do tipo de um valor"""
        if value is None:
            return 'none'
        # Verificar bool antes de int, pois bool é subclasse de int em Python
        if isinstance(value, bool):
            return 'bool'
        for type_name, type_class in TypeSystem.TYPES.items():
            if isinstance(value, type_class):
                return type_name
        return 'unknown'

    @staticmethod
    def is_compatible(left_type: str, right_type: str, operation: str) -> bool:
        """Verifica se dois tipos são compatíveis para uma operação"""
        numeric_types = {'int', 'float'}
        string_types = {'str'}

        if operation in ['+', '-', '*', '/', '%', '==', '!=', '<', '>', '<=', '>=']:
            if operation == '+' and all(t in string_types for t in [left_type, right_type]):
                return True  # concatenação de strings
            if operation == '+' and all(t == 'list' for t in [left_type, right_type]):
                return True  # concatenação de listas
            if all(t in numeric_types for t in [left_type, right_type]):
                return True  # operações numéricas
            if operation in ['==', '!=']:
                # Permitir comparação de igualdade entre valores None e qualquer outro tipo,
                # ou quando um dos valores tem tipo desconhecido (objetos proxy, XML, etc.).
                if left_type == right_type or left_type == 'none' or right_type == 'none' or left_type == 'unknown' or right_type == 'unknown':
                    return True

        if operation in ['and', 'or', 'not'] and all(t == 'bool' for t in [left_type, right_type]):
            return True  # operações booleanas

        return False

    @staticmethod
    def convert_type(value: Any, target_type: str) -> Any:
        """Converte um valor para o tipo alvo"""
        try:
            if target_type == 'int':
                return int(value)
            elif target_type == 'float':
                return float(value)
            elif target_type == 'str':
                return str(value)
            elif target_type == 'bool':
                return bool(value)
            elif target_type == 'list':
                return list(value) if hasattr(value, '__iter__') else [value]
            else:
                return value
        except (ValueError, TypeError):
            raise ValueError(f"Não é possível converter {TypeSystem.get_type_name(value)} para {target_type}")

    @staticmethod
    def infer_result_type(left_type: str, right_type: str, operation: str) -> str:
        """Infere o tipo do resultado de uma operação"""
        if operation == '+':
            if left_type == 'str' or right_type == 'str':
                return 'str'
            elif left_type == 'float' or right_type == 'float':
                return 'float'
            else:
                return 'int'
        elif operation in ['-', '*', '/', '%']:
            if left_type == 'float' or right_type == 'float':
                return 'float'
            else:
                return 'int'
        elif operation in ['==', '!=', '<', '>', '<=', '>=']:
            return 'bool'
        elif operation in ['and', 'or']:
            return 'bool'
        else:
            return left_type  # tipo padrão

class FuncaoNaoEncontrada(ValueError):
    """Erro específico para chamada de função/comando inexistente. É uma
    subclasse de ValueError (mantém compatibilidade com quem já captura
    ValueError genérico), mas tem um tipo próprio para que os pontos do
    interpretador que tentam avaliação especulativa (e por segurança
    engolem exceções genéricas para cair de volta em outro parsing) possam
    distinguir "não é isso que eu pensava" de "o usuário chamou algo que
    não existe" — este último deve sempre ser reportado, nunca escondido."""
    pass

class ReturnValue(Exception):
    def __init__(self, value: Any = None):
        self.value = value

class CookieScriptVM:
    def __init__(self, modo: str = 'silencioso'):
        self.modo = modo
        self.vars: Dict[str, Any] = {}
        self.functions: Dict[str, Dict[str, Any]] = {}  # Novo: funções definidas pelo usuário
        self.modulos = {
            'filesystem': FileSystemOps(),
            'network': NetworkWebOps(),
            'crypto': CryptoOps(),
            'python': PythonPackageOps(self),
            'database': DatabaseOps(),
            'math': MathOps(),
            'time': TimeOps(),
            'string': StringOps(),
            'json': JsonOps(),
            'encoding': EncodingOps(),
            'xml': XMLOps(),
            'logging': LoggingOps(),
            'system': SystemOps(),
            'html': HTMLOps(),
            'webservice': WebServiceOps(),
        }
        self.funcoes_registradas: Dict[str, Callable] = {}

    def registrar_funcao(self, nome: str, funcao: Callable):
        self.funcoes_registradas[nome] = funcao

    def registrar_modulo(self, nome: str, modulo: Any):
        self.modulos[nome] = modulo

    @staticmethod
    def _remover_comentario(linha: str) -> str:
        """Remove um comentário // no final da linha, sem mexer em // que esteja
        dentro de uma string literal (aspas simples ou duplas)."""
        dentro_string = None
        escape = False
        i = 0
        while i < len(linha) - 1:
            char = linha[i]
            if escape:
                escape = False
                i += 1
                continue
            if char == '\\':
                escape = True
                i += 1
                continue
            if char in ('"', "'"):
                if not dentro_string:
                    dentro_string = char
                elif dentro_string == char:
                    dentro_string = None
                i += 1
                continue
            if not dentro_string and char == '/' and linha[i + 1] == '/':
                return linha[:i].rstrip()
            i += 1
        return linha

    def executar(self, codigo_cookiescript: str) -> Any:
        resultado = None
        # Remove comentários de fim de linha uma única vez, preservando o
        # número de linhas (importante para a contagem de { } nos blocos).
        linhas = [self._remover_comentario(l) for l in codigo_cookiescript.splitlines()]
        i = 0

        while i < len(linhas):
            linha = linhas[i].strip()
            if not linha:
                i += 1
                continue
            numero_linha = i + 1  # 1-indexado, pro erro apontar a linha certa do arquivo

            try:
                # Definição de função
                if linha.startswith('function '):
                    resultado_func = self._processar_funcao(linhas, i)
                    i = resultado_func.get('nova_posicao', i + 1)
                    continue

                # Controle de fluxo: if
                if linha.startswith('if '):
                    resultado_if = self._processar_if(linhas, i)
                    resultado = resultado_if.get('resultado')
                    i = resultado_if.get('nova_posicao', i + 1)
                    continue

                # Controle de fluxo: for
                elif linha.startswith('for '):
                    resultado_for = self._processar_for(linhas, i)
                    resultado = resultado_for.get('resultado')
                    i = resultado_for.get('nova_posicao', i + 1)
                    continue

                # Controle de fluxo: while
                elif linha.startswith('while '):
                    resultado_while = self._processar_while(linhas, i)
                    resultado = resultado_while.get('resultado')
                    i = resultado_while.get('nova_posicao', i + 1)
                    continue

                # Controle de fluxo: try/catch
                elif linha.startswith('try {'):
                    resultado_try = self._processar_try_catch(linhas, i)
                    resultado = resultado_try.get('resultado')
                    i = resultado_try.get('nova_posicao', i + 1)
                    continue

                # Comando/atribuição normal (pode se estender por várias linhas)
                linha_logica, prox_i = self._linha_logica(linhas, i)
                resultado = self._executar_linha_comando(linha_logica)
                i = prox_i
            except CookieScriptError:
                raise  # já tem a linha certa (de um nível mais interno), não embrulha de novo
            except Exception as e:
                raise CookieScriptError(numero_linha, linha, e) from e

        return resultado

    @staticmethod
    def _contar_balanco(texto: str) -> int:
        """Conta (abre - fecha) de (), [], {} em texto, ignorando o que está
        dentro de strings literais."""
        dentro_string = None
        escape = False
        saldo = 0
        for char in texto:
            if escape:
                escape = False
                continue
            if char == '\\':
                escape = True
                continue
            if char in ('"', "'"):
                if not dentro_string:
                    dentro_string = char
                elif dentro_string == char:
                    dentro_string = None
                continue
            if not dentro_string:
                if char in '([{':
                    saldo += 1
                elif char in ')]}':
                    saldo -= 1
        return saldo

    def _linha_logica(self, linhas: List[str], i: int):
        """Para comandos/atribuições normais (fora de abertura de bloco), junta
        linhas físicas subsequentes enquanto parênteses/colchetes/chaves não
        fecharem — permite chamadas de função e literais de lista/dict que
        ocupam várias linhas."""
        saldo = self._contar_balanco(linhas[i])
        partes = [linhas[i].strip()]
        j = i
        limite = len(linhas)
        while saldo > 0 and j + 1 < limite:
            j += 1
            partes.append(linhas[j].strip())
            saldo += self._contar_balanco(linhas[j])
        return ' '.join(p for p in partes if p), j + 1

    def _executar_linha_comando(self, linha: str) -> Any:
        """Executa uma linha simples: atribuição (var = expr) ou comando solto."""
        var_name, comando = self._split_assignment(linha)
        if var_name is not None:
            resultado = self._executar_comando(comando)
            self.vars[var_name] = resultado
            if self.modo == 'debug':
                print(f'[VAR] {var_name} = {resultado}')
            return resultado
        return self._executar_comando(linha)

    def _split_assignment(self, linha: str):
        """Detecta 'nome = expressao' no nível superior da linha, sem confundir
        com '==', '!=', '>=', '<=' nem com '=' dentro de strings/parênteses."""
        dentro_string = None
        escape = False
        profundidade = 0
        i = 0
        while i < len(linha):
            char = linha[i]
            if escape:
                escape = False
                i += 1
                continue
            if char == '\\':
                escape = True
                i += 1
                continue
            if char in ('"', "'"):
                if not dentro_string:
                    dentro_string = char
                elif dentro_string == char:
                    dentro_string = None
                i += 1
                continue
            if not dentro_string:
                if char in '([{':
                    profundidade += 1
                elif char in ')]}':
                    profundidade -= 1
                elif char == '=' and profundidade == 0:
                    anterior = linha[i - 1] if i > 0 else ''
                    proximo = linha[i + 1] if i + 1 < len(linha) else ''
                    if anterior not in ('=', '!', '>', '<') and proximo != '=':
                        nome = linha[:i].strip()
                        if nome and re.match(r'^[A-Za-z_]\w*$', nome):
                            return nome, linha[i + 1:].strip()
                        return None, linha
            i += 1
        return None, linha

    _OPERADORES_ARITMETICOS = [' + ', ' - ', ' * ', ' / ', ' % ']

    def _tem_operador_aritmetico_top_level(self, expr: str) -> bool:
        """Detecta, de forma segura (ignorando strings e o que está dentro de
        parênteses/colchetes/chaves), se existe um operador aritmético de
        nível superior em expr. Substitui a checagem ingênua 'op in expr',
        que confundia, por exemplo, 'log("a" + b)' — um simples comando que
        só por acaso contém ' + ' dentro dos parênteses do argumento — com
        uma expressão aritmética de nível superior."""
        for op in self._OPERADORES_ARITMETICOS:
            if self._split_top_level(expr, op) is not None:
                return True
        return False

    def _eh_expressao_condicional(self, comando: str) -> bool:
        """Detecta, de forma segura (ignorando strings/parênteses), se o
        comando é uma comparação (==, !=, >, <, >=, <=) ou expressão lógica
        (and/or/not) de nível superior — para que possa ser avaliado e
        atribuído a uma variável como valor booleano."""
        for op in [' and ', ' or ', '==', '!=', '>=', '<=', '>', '<']:
            if self._split_top_level(comando, op) is not None:
                return True
        return bool(re.match(r'^not\s+\S', comando))

    def _executar_comando(self, comando: str) -> Any:
        comando = comando.strip()
        if not comando:
            return None

        # Verificar se é uma comparação/expressão lógica (prioridade sobre aritmética,
        # para que "a > b + 1" seja tratado como comparação, não como soma)
        if self._eh_expressao_condicional(comando):
            return self._avaliar_condicao(comando)

        # Verificar se é expressão aritmética ou de concatenação (apenas no
        # nível superior — um ' + ' dentro dos parênteses de uma chamada de
        # função, como em log("a" + b), não conta)
        if self._tem_operador_aritmetico_top_level(comando):
            return self._avaliar_expressao(comando)

        if '(' not in comando:
            return self._parse_valor(comando)

        nome_func = comando[:comando.index('(')].strip()
        args_str = comando[comando.index('(') + 1:-1].strip()
        args, kwargs = self._parse_args(args_str)

        if '.' in nome_func:
            modulo_nome, funcao_nome = nome_func.split('.', 1)
            modulo = self.modulos.get(modulo_nome)
            if modulo:
                func = getattr(modulo, funcao_nome, None)
                if func:
                    return func(*args, **kwargs)
        else:
            # Verificar se é função definida pelo usuário
            if nome_func in self.functions:
                return self._chamar_funcao(nome_func, args)

            # Verificar funções registradas
            func = self.funcoes_registradas.get(nome_func)
            if func:
                return func(*args, **kwargs)

        # 'log' é uma função nativa sempre disponível (equivalente a um print),
        # mesmo que a aplicação hospedeira não registre nada explicitamente.
        if nome_func == 'log':
            if args:
                mensagem = ' '.join(str(a) for a in args)
            elif kwargs:
                mensagem = ' '.join(f'{k}={v}' for k, v in kwargs.items())
            else:
                mensagem = ''
            print(mensagem)
            return mensagem

        # 'ler_entrada' é outra função nativa sempre disponível: lê uma
        # linha do usuário (equivalente a um input()), usada por scripts
        # interativos como jogos de texto.
        if nome_func == 'ler_entrada':
            prompt = kwargs.get('prompt', '')
            if not prompt and args:
                prompt = args[0]
            try:
                return input(str(prompt) if prompt else '')
            except EOFError:
                # Sem entrada disponível (ex.: executado num ambiente sem
                # stdin interativo, como a IDE web) — devolve string vazia
                # em vez de travar o processo.
                return ''

        raise FuncaoNaoEncontrada(f'Função não encontrada: {nome_func}')

    def _avaliar_expressao(self, expr: str) -> Any:
        """Avalia uma expressão aritmética ou de concatenação com verificação de tipos"""
        expr = expr.strip()

        # Suporte para operações aritméticas básicas
        operations = [
            (' - ', lambda a, b: a - b),
            (' + ', lambda a, b: a + b if not isinstance(a, str) and not isinstance(b, str) else str(a) + str(b)),
            (' * ', lambda a, b: a * b),
            (' / ', lambda a, b: a / b)
        ]

        for op_symbol, op_func in operations:
            split_result = self._split_top_level(expr, op_symbol)
            if split_result is not None:
                left_expr, right_expr = split_result
                left = self._parse_valor(left_expr.strip())
                right = self._parse_valor(right_expr.strip())
                left_type = TypeSystem.get_type_name(left)
                right_type = TypeSystem.get_type_name(right)

                # Para concatenação de strings, permitir sempre
                if op_symbol == ' + ' and (left_type == 'str' or right_type == 'str'):
                    return str(left) + str(right)

                # Para outras operações, verificar compatibilidade
                if TypeSystem.is_compatible(left_type, right_type, op_symbol.strip()):
                    return op_func(left, right)
                else:
                    raise TypeError(f"Tipos incompatíveis para {op_symbol.strip()}: {left_type} e {right_type}")

        # Se não encontrou operação, tentar parse normal
        return self._parse_valor(expr)

    _RE_ELSE_IF = re.compile(r'^\}?\s*else\s+if\s+(.+?)\s*\{$')
    _RE_ELSE = re.compile(r'^\}?\s*else\s*\{$')

    def _processar_if(self, linhas: List[str], posicao_inicial: int) -> Dict[str, Any]:
        """Processa estrutura if / else if / else (cadeia encadeada)"""
        linha_if = linhas[posicao_inicial].strip()

        # Extrair condição: if CONDICAO {
        condicao_match = re.match(r'if\s+(.+?)\s*\{', linha_if)
        if not condicao_match:
            raise ValueError(f"Sintaxe if inválida: {linha_if}")

        condicao_atual = condicao_match.group(1).strip()
        pos_abertura = posicao_inicial
        resultado = None
        ja_executou = False

        while True:
            bloco, pos_fecha = self._extrair_bloco(linhas, pos_abertura)

            # Só avalia a condição se nenhum ramo anterior da cadeia já rodou
            if not ja_executou and self._avaliar_condicao(condicao_atual):
                resultado = self._executar_bloco(bloco)
                ja_executou = True

            proxima_linha = linhas[pos_fecha].strip() if pos_fecha < len(linhas) else ""
            elif_match = self._RE_ELSE_IF.match(proxima_linha)

            if elif_match:
                # Continua a cadeia: "} else if CONDICAO {" vira o próximo "if"
                condicao_atual = elif_match.group(1).strip()
                pos_abertura = pos_fecha
                continue

            if self._RE_ELSE.match(proxima_linha):
                bloco_else, pos_fecha_else = self._extrair_bloco(linhas, pos_fecha)
                if not ja_executou:
                    resultado = self._executar_bloco(bloco_else)
                    ja_executou = True
                nova_posicao = pos_fecha_else + 1
            else:
                nova_posicao = pos_fecha + 1

            break

        return {'resultado': resultado, 'nova_posicao': nova_posicao}

    def _processar_for(self, linhas: List[str], posicao_inicial: int) -> Dict[str, Any]:
        """Processa loop for"""
        linha_for = linhas[posicao_inicial].strip()

        # Extrair parâmetros: for VAR in LISTA {
        for_match = re.match(r'for\s+(\w+)\s+in\s+(.+?)\s*\{', linha_for)
        if not for_match:
            raise ValueError(f"Sintaxe for inválida: {linha_for}")

        var_name = for_match.group(1)
        lista_expr = for_match.group(2).strip()

        # Avaliar lista
        lista = self._parse_valor(lista_expr)
        if not isinstance(lista, (list, range)):
            raise ValueError(f"For loop requer uma lista, encontrado: {type(lista)}")

        # Encontrar bloco
        bloco, posicao_final = self._extrair_bloco(linhas, posicao_inicial)

        # Executar loop
        resultado = None
        for item in lista:
            self.vars[var_name] = item
            resultado = self._executar_bloco(bloco)

        return {'resultado': resultado, 'nova_posicao': posicao_final + 1}

    def _processar_while(self, linhas: List[str], posicao_inicial: int) -> Dict[str, Any]:
        """Processa loop while"""
        linha_while = linhas[posicao_inicial].strip()

        # Extrair condição: while CONDICAO {
        while_match = re.match(r'while\s+(.+?)\s*\{', linha_while)
        if not while_match:
            raise ValueError(f"Sintaxe while inválida: {linha_while}")

        condicao_str = while_match.group(1).strip()

        # Encontrar bloco
        bloco, posicao_final = self._extrair_bloco(linhas, posicao_inicial)

        # Executar loop
        resultado = None
        max_iteracoes = 10000  # Prevenção de loop infinito
        iteracao = 0

        while iteracao < max_iteracoes:
            condicao_resultado = self._avaliar_condicao(condicao_str)
            if not condicao_resultado:
                break

            resultado = self._executar_bloco(bloco)
            iteracao += 1

        if iteracao >= max_iteracoes:
            raise ValueError("Loop while excedeu limite de iterações (10000)")

        return {'resultado': resultado, 'nova_posicao': posicao_final + 1}

    def _processar_try_catch(self, linhas: List[str], posicao_inicial: int) -> Dict[str, Any]:
        """Processa estrutura try/catch"""
        # Extrair bloco try (mesma lógica usada para if/else, já que "} catch {"
        # fecha o try e abre o catch, assim como "} else {" faz com o if)
        bloco_try, posicao_fim_try = self._extrair_bloco(linhas, posicao_inicial)

        proxima_linha = linhas[posicao_fim_try].strip() if posicao_fim_try < len(linhas) else ""
        has_catch = proxima_linha.startswith('} catch {') or proxima_linha == '} catch {'

        resultado = None
        erro_ocorrido = None
        try:
            # Executar bloco try
            resultado = self._executar_bloco(bloco_try)
        except Exception as e:
            erro_ocorrido = str(e)

        if has_catch:
            # Sempre é preciso extrair o bloco catch para saber onde ele
            # termina, mesmo que não vá ser executado (sem erro).
            bloco_catch, posicao_fim_catch = self._extrair_bloco(linhas, posicao_fim_try)
            nova_posicao = posicao_fim_catch + 1
            if erro_ocorrido:
                self.vars['error_message'] = erro_ocorrido
                resultado = self._executar_bloco(bloco_catch)
        else:
            nova_posicao = posicao_fim_try + 1
            if erro_ocorrido:
                # Re-raise se não há catch
                raise ValueError(erro_ocorrido)

        return {'resultado': resultado, 'nova_posicao': nova_posicao}

    def _processar_funcao(self, linhas: List[str], posicao_inicial: int) -> Dict[str, Any]:
        """Processa definição de função"""
        linha_func = linhas[posicao_inicial].strip()

        # Extrair assinatura: function nome(param1, param2) {
        func_match = re.match(r'function\s+(\w+)\s*\(([^)]*)\)\s*\{', linha_func)
        if not func_match:
            raise ValueError(f"Sintaxe de função inválida: {linha_func}")

        nome_func = func_match.group(1)
        params_str = func_match.group(2).strip()

        # Parse parâmetros
        params = [p.strip() for p in params_str.split(',') if p.strip()]

        # Extrair corpo da função
        corpo_func, posicao_final = self._extrair_bloco(linhas, posicao_inicial)

        # Armazenar função
        self.functions[nome_func] = {
            'params': params,
            'body': corpo_func,
            'posicao': posicao_inicial
        }

        return {'nova_posicao': posicao_final + 1}

    def _chamar_funcao(self, nome_func: str, args: List[Any]) -> Any:
        """Chama uma função definida pelo usuário"""
        if nome_func not in self.functions:
            raise FuncaoNaoEncontrada(f'Função não encontrada: {nome_func}')

        func_def = self.functions[nome_func]

        # Verificar número de argumentos
        if len(args) != len(func_def['params']):
            print(f'[DEBUG_CHAMAR_FUNC] nome_func={nome_func} params={func_def["params"]} args={args}')
            raise ValueError(f'Função {nome_func} espera {len(func_def["params"])} argumentos, recebeu {len(args)}')

        # Criar escopo local (salvar variáveis globais existentes)
        vars_globais = self.vars.copy()

        # Definir parâmetros como variáveis
        for param, arg in zip(func_def['params'], args):
            # Tentar converter para tipos apropriados
            if isinstance(arg, str) and arg.isdigit():
                self.vars[param] = int(arg)
            elif isinstance(arg, str) and arg.replace('.', '').isdigit():
                self.vars[param] = float(arg)
            else:
                self.vars[param] = arg

        # Executar corpo da função
        try:
            resultado = self._executar_bloco(func_def['body'])
        except ReturnValue as retorno:
            resultado = retorno.value

        # Não restaurar variáveis globais - permitir que modificações persistam
        # (comportamento de função que modifica o escopo global)

        return resultado

    def _avaliar_condicao(self, condicao_str: str) -> bool:
        """Avalia uma condição booleana"""
        condicao_str = condicao_str.strip()

        # Suporte para operadores lógicos
        if ' and ' in condicao_str:
            partes = condicao_str.split(' and ')
            return all(self._avaliar_condicao(parte.strip()) for parte in partes)
        elif ' or ' in condicao_str:
            partes = condicao_str.split(' or ')
            return any(self._avaliar_condicao(parte.strip()) for parte in partes)
        elif condicao_str.startswith('not '):
            return not self._avaliar_condicao(condicao_str[4:].strip())

        # Função auxiliar para parse e conversão inteligente
        def parse_com_tipo(val_str: str) -> Any:
            val_str = val_str.strip()
            # Verificar se é literal numérico
            if val_str.isdigit():
                return int(val_str)
            elif val_str.replace('.', '').isdigit() and val_str.count('.') <= 1:
                try:
                    return float(val_str)
                except ValueError:
                    pass
            elif val_str.lower() in ['true', 'false']:
                return val_str.lower() == 'true'
            elif val_str.lower() == 'none':
                return None
            # Verificar se é uma chamada de função ou comando
            elif '(' in val_str and ')' in val_str:
                # Executar como comando
                try:
                    return self._executar_comando(val_str)
                except FuncaoNaoEncontrada:
                    # Isso não é ambiguidade de parsing: o usuário chamou uma
                    # função/comando que não existe. Deve estourar, não virar
                    # silenciosamente a string literal "nome_func(...)".
                    raise
                except Exception:
                    # Outros erros (ex.: tipos incompatíveis numa tentativa
                    # especulativa) ainda caem de volta para o parse normal.
                    pass
            # Caso contrário, parse normalmente
            val = self._parse_valor(val_str)
            return val

        # Operadores de comparação
        for op in ['==', '!=', '>=', '<=', '>', '<']:
            if op in condicao_str:
                esquerda, direita = condicao_str.split(op, 1)
                left_val = parse_com_tipo(esquerda)
                right_val = parse_com_tipo(direita)
                left_type = TypeSystem.get_type_name(left_val)
                right_type = TypeSystem.get_type_name(right_val)

                if TypeSystem.is_compatible(left_type, right_type, op):
                    if op == '==':
                        return left_val == right_val
                    elif op == '!=':
                        return left_val != right_val
                    elif op == '>':
                        return left_val > right_val
                    elif op == '<':
                        return left_val < right_val
                    elif op == '>=':
                        return left_val >= right_val
                    elif op == '<=':
                        return left_val <= right_val
                else:
                    raise TypeError(f"Tipos incompatíveis para {op}: {left_type} e {right_type}")

        # Valor booleano direto ou variável
        valor = parse_com_tipo(condicao_str)
        return bool(valor)

    def _extrair_bloco(self, linhas: List[str], posicao_inicial: int) -> tuple:
        """Extrai um bloco de código entre { }"""
        bloco = []
        posicao = posicao_inicial + 1  # Pular linha de abertura
        nivel_chaves = 1

        while posicao < len(linhas) and nivel_chaves > 0:
            linha = linhas[posicao]

            # Contar { e } na linha
            for char in linha:
                if char == '{':
                    nivel_chaves += 1
                elif char == '}':
                    nivel_chaves -= 1
                    if nivel_chaves == 0:
                        break

            if nivel_chaves > 0:
                bloco.append(linha)
            elif nivel_chaves == 0:
                # Se chegou a 0, não adicionar esta linha (é o fechamento)
                break

            posicao += 1

        if nivel_chaves > 0:
            raise ValueError("Bloco não fechado com }")

        # posicao aponta para a linha que contém a chave de fechamento deste
        # bloco (que pode ser só "}" ou algo como "} else {" / "} catch {").
        # É responsabilidade de quem chama decidir se deve inspecionar essa
        # linha (para detectar else/catch) ou avançar uma posição além dela.
        return bloco, posicao

    def _executar_bloco(self, bloco: List[str]) -> Any:
        """Executa um bloco de código"""
        resultado = None
        i = 0

        while i < len(bloco):
            linha = bloco[i].strip()
            if not linha or linha.startswith('//'):
                i += 1
                continue

            # Retorno de função
            if linha.startswith('return'):
                expr = linha[len('return'):].strip()
                if expr:
                    raise ReturnValue(self._executar_comando(expr))
                raise ReturnValue(None)

            # Controle de fluxo aninhado: if
            if linha.startswith('if '):
                resultado_if = self._processar_if(bloco, i)
                resultado = resultado_if.get('resultado')
                i = resultado_if.get('nova_posicao', i + 1)
                continue

            # Controle de fluxo aninhado: for
            elif linha.startswith('for '):
                resultado_for = self._processar_for(bloco, i)
                resultado = resultado_for.get('resultado')
                i = resultado_for.get('nova_posicao', i + 1)
                continue

            # Controle de fluxo aninhado: while
            elif linha.startswith('while '):
                resultado_while = self._processar_while(bloco, i)
                resultado = resultado_while.get('resultado')
                i = resultado_while.get('nova_posicao', i + 1)
                continue

            # Controle de fluxo aninhado: try/catch
            elif linha.startswith('try {'):
                resultado_try = self._processar_try_catch(bloco, i)
                resultado = resultado_try.get('resultado')
                i = resultado_try.get('nova_posicao', i + 1)
                continue

            # Comando/atribuição normal (pode se estender por várias linhas)
            linha_logica, prox_i = self._linha_logica(bloco, i)
            resultado = self._executar_linha_comando(linha_logica)
            i = prox_i

        return resultado

    def _parse_args(self, args_str: str) -> (List[Any], Dict[str, Any]):
        if not args_str:
            return [], {}
        args = []
        kwargs: Dict[str, Any] = {}
        partes = self._split_args(args_str)
        for parte in partes:
            chave, valor = self._split_arg_kv(parte)
            if chave is not None:
                kwargs[chave.strip()] = self._parse_valor(valor.strip())
            else:
                args.append(self._parse_valor(parte.strip()))
        return args, kwargs

    def _split_arg_kv(self, parte: str) -> (str, str):
        dentro_string = False
        escape = False
        profundidade = 0
        for i, char in enumerate(parte):
            if escape:
                escape = False
                continue
            if char == '\\':
                escape = True
                continue
            if char in ['\"', "'"]:
                if not dentro_string:
                    dentro_string = char
                elif dentro_string == char:
                    dentro_string = False
                continue
            if char in '([{' and not dentro_string:
                profundidade += 1
            elif char in ')]}' and not dentro_string:
                profundidade -= 1
            elif char == '=' and not dentro_string and profundidade == 0:
                # Não confundir com ==, !=, >=, <=
                anterior = parte[i - 1] if i > 0 else ''
                proximo = parte[i + 1] if i + 1 < len(parte) else ''
                if anterior not in ('=', '!', '>', '<') and proximo != '=':
                    return parte[:i], parte[i + 1:]
        return None, None

    def _split_args(self, args_str: str) -> List[str]:
        partes = []
        atual = ''
        profundidade = 0
        dentro_string = False
        escape = False
        for char in args_str:
            if escape:
                atual += char
                escape = False
                continue
            if char == '\\':
                atual += char
                escape = True
                continue
            if char in ['\"', "'"]:
                atual += char
                if not dentro_string:
                    dentro_string = char
                elif dentro_string == char:
                    dentro_string = False
                continue
            if char in '([{' and not dentro_string:
                profundidade += 1
            elif char in ')]}' and not dentro_string:
                profundidade -= 1
            if char == ',' and profundidade == 0 and not dentro_string:
                partes.append(atual.strip())
                atual = ''
            else:
                atual += char
        if atual.strip():
            partes.append(atual.strip())
        return partes

    def _split_top_level(self, expr: str, delimiter: str):
        dentro_string = None
        escape = False
        profundidade = 0
        i = 0
        while i < len(expr):
            char = expr[i]
            if escape:
                escape = False
                i += 1
                continue
            if char == '\\':
                escape = True
                i += 1
                continue
            if char in ['\"', "'"]:
                if not dentro_string:
                    dentro_string = char
                elif dentro_string == char:
                    dentro_string = None
                i += 1
                continue
            if not dentro_string:
                if char in '([{':
                    profundidade += 1
                elif char in ')]}':
                    profundidade -= 1
                elif profundidade == 0 and expr.startswith(delimiter, i):
                    return expr[:i], expr[i + len(delimiter):]
            i += 1
        return None

    def _parse_valor(self, valor: str) -> Any:
        if valor.startswith('"') and valor.endswith('"'):
            return valor[1:-1]
        if valor.startswith("'") and valor.endswith("'"):
            return valor[1:-1]
        if valor.lower() == 'true':
            return True
        if valor.lower() == 'false':
            return False
        if valor.lower() == 'none':
            return None
        if valor.isdigit():
            return int(valor)
        try:
            return float(valor)
        except ValueError:
            pass
        if valor.startswith('[') and valor.endswith(']'):
            interno = valor[1:-1].strip()
            if not interno:
                return []
            return [self._parse_valor(item.strip()) for item in self._split_args(interno)]
        if valor.startswith('{') and valor.endswith('}'):
            interno = valor[1:-1].strip()
            if not interno:
                return {}
            d = {}
            for item in self._split_args(interno):
                if ':' in item:
                    chave, valor_item = item.split(':', 1)
                    d[self._parse_valor(chave.strip())] = self._parse_valor(valor_item.strip())
            return d
        if valor in self.vars:
            return self.vars[valor]

        # Avaliar expressões simples que contenham operadores de nível
        # superior (não dentro de parênteses de uma chamada de função)
        if self._tem_operador_aritmetico_top_level(valor):
            try:
                return self._avaliar_expressao(valor)
            except Exception:
                pass

        # Verificar se é uma chamada de função ou comando
        if '(' in valor and ')' in valor:
            try:
                return self._executar_comando(valor)
            except FuncaoNaoEncontrada:
                # Mesmo raciocínio: função/comando inexistente é um erro real
                # do script do usuário, não deve virar a string crua.
                raise
            except Exception:
                # Se falhar, continuar com parsing normal
                pass

        return valor
