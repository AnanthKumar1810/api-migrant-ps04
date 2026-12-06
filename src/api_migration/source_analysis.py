"""Read-only bounded abstract interpretation of Python REST consumer code.

Parses ASTs; never imports, evals, compiles or executes repository code. Findings
describe supported static flows, not proof of runtime reachability or correctness.
"""
from __future__ import annotations
import ast
from dataclasses import dataclass, field
from urllib.parse import urlsplit
from .contract_diff import stable_id


@dataclass
class Value:
    kind: str = 'unknown'
    data: object = None
    node: object = None
    file: str | None = None


UNKNOWN = Value()


@dataclass
class Function:
    key: str
    module: str
    node: object
    file: str
    owner: str | None = None


class Analyzer:
    def __init__(self, sources, operations, changes, max_depth=3):
        self.sources, self.operations, self.changes = sources, operations, changes
        self.max_depth = max_depth
        self.modules, self.environments, self.functions, self.classes = {}, {}, {}, {}
        self.calls, self.usages, self.gaps, self._visited = {}, {}, {}, set()
        self.current_file, self.current_function, self.stack = '', '<module>', []
        self._steps = 0
        for path, text in sorted(sources.items()):
            name = path.removesuffix('.py').replace('/', '.')
            if name.startswith('src.'):
                name = name[4:]
            name = name.removesuffix('.__init__')
            try:
                tree = ast.parse(text, filename=path)
            except (SyntaxError, RecursionError) as error:
                self.current_file = path
                self.gap('PYTHON_PARSE_FAILED', None, str(error).splitlines()[0][:180])
                continue
            if name in self.modules:
                self.current_file = path
                self.gap('MODULE_NAME_COLLISION',None,'Multiple source files resolve to the same Python module')
                continue
            self.modules[name] = (path, tree)
            self.environments[name] = {}
            for node in tree.body:
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and node.decorator_list:
                    self.current_file = path
                    self.gap('DECORATOR_FLOW_UNRESOLVED',node,'Runtime decorators may alter this callable')
                if isinstance(node,ast.ClassDef) and node.bases:
                    self.current_file = path
                    self.gap('INHERITANCE_UNRESOLVED',node,'Inherited methods and attributes are not resolved')
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    key = name + '.' + node.name
                    self.functions[key] = Function(key, name, node, path)
                    self.environments[name][node.name] = Value('function', key)
                elif isinstance(node, ast.ClassDef):
                    key = name + '.' + node.name
                    methods = {}
                    for method in node.body:
                        if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            mkey = key + '.' + method.name
                            self.functions[mkey] = Function(mkey, name, method, path, key)
                            methods[method.name] = mkey
                    self.classes[key] = methods
                    self.environments[name][node.name] = Value('class', key)
        # Collect import bindings first; no Python import statement is executed.
        for name, (path, tree) in self.modules.items():
            self.current_file = path
            env = self.environments[name]
            for node in tree.body:
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    self.imports(name, node, env)
        for name, (path, tree) in self.modules.items():
            self.current_file, self.current_function = path, '<module>'
            env = self.environments[name]
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    self.statement(node, env)

    def span(self, node, file=None):
        file = file or self.current_file
        return {'path':file, 'start_line':getattr(node,'lineno',1),
                'end_line':getattr(node,'end_lineno',getattr(node,'lineno',1)),
                'start_column':getattr(node,'col_offset',0),
                'end_column':getattr(node,'end_col_offset',0),
                'snippet':(ast.get_source_segment(self.sources.get(file,''),node) or '')[:600] if node else ''}

    def gap(self, code, node, detail):
        row = {'code':code,'source':self.span(node),'function':self.current_function,'detail':detail,
               'call_chain':list(self.stack)}
        self.gaps[stable_id('gap',[code,row['source']['path'],row['source']['start_line'],detail])] = row

    def imports(self, module, node, env):
        names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
        if any(n.split(".")[0] in ("urllib", "aiohttp", "urllib3") for n in names):
            self.gap("HTTP_LIBRARY_UNSUPPORTED",node,"Only requests and synchronous httpx are supported")
        if isinstance(node, ast.Import):
            for alias in node.names:
                env[alias.asname or alias.name.split('.')[0]] = Value('module',alias.name if alias.asname else alias.name.split('.')[0])
        else:
            target = node.module or ''
            if node.level:
                parent = module.split('.')[:-node.level]
                target = '.'.join(parent + ([target] if target else []))
            for alias in node.names:
                if alias.name == '*':
                    self.gap('STAR_IMPORT_UNRESOLVED',node,'Star imports prevent reliable name binding')
                    continue
                qualified = target + '.' + alias.name
                if qualified in self.functions:
                    value = Value('function',qualified)
                elif qualified in self.classes:
                    value = Value('class',qualified)
                elif qualified in self.modules:
                    value = Value('module',qualified)
                else:
                    value = Value('symbol',qualified)
                env[alias.asname or alias.name] = value

    def assign(self, target, value, env):
        if isinstance(target, ast.Name):
            env[target.id] = value
        elif isinstance(target, ast.Attribute):
            obj = self.expression(target.value,env)
            if obj.kind == 'object':
                obj.data['attributes'][target.attr] = value
            else:
                self.gap('ATTRIBUTE_ASSIGNMENT_UNRESOLVED',target,'Unsupported object mutation')
        elif isinstance(target, ast.Subscript):
            obj,key = self.expression(target.value,env),self.expression(target.slice,env)
            if obj.kind == 'dict' and key.kind == 'constant' and isinstance(key.data,str):
                obj.data[key.data] = value
            else:
                self.gap('DYNAMIC_MUTATION_UNRESOLVED',target,'Dynamic dictionary mutation is not followed')
        else:
            self.gap('ASSIGNMENT_UNRESOLVED',target,'Destructuring assignments are outside this profile')

    def statement(self, node, env):
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            module = next((name for name,(path,_) in self.modules.items() if path==self.current_file),'')
            self.imports(module,node,env)
        elif isinstance(node, (ast.Assign,ast.AnnAssign)):
            value = self.expression(node.value,env) if node.value else UNKNOWN
            for target in node.targets if isinstance(node,ast.Assign) else [node.target]:
                self.assign(target,value,env)
        elif isinstance(node,ast.Return):
            return self.expression(node.value,env) if node.value else UNKNOWN
        elif isinstance(node,ast.Expr):
            self.expression(node.value,env)
        elif isinstance(node,ast.With):
            for item in node.items:
                value = self.expression(item.context_expr,env)
                if item.optional_vars:
                    self.assign(item.optional_vars,value,env)
            return self.body(node.body,env)
        elif isinstance(node,ast.If):
            self.expression(node.test,env)
            left,right=dict(env),dict(env)
            a,b=self.body(node.body,left),self.body(node.orelse,right)
            for key in set(left)|set(right):
                x,y=left.get(key,UNKNOWN),right.get(key,UNKNOWN)
                env[key]=x if self.equal(x,y) else UNKNOWN
            if a is not None or b is not None:
                self.gap('BRANCH_FLOW_UNRESOLVED',node,'Multiple return/control-flow paths are conservatively merged')
                if a is not None and b is not None:
                    return a if self.equal(a,b) else UNKNOWN
        elif isinstance(node,ast.Try):
            self.gap('EXCEPTION_FLOW_UNRESOLVED',node,'Exception-dependent dataflow needs review')
            values=[self.body(node.body,dict(env))]
            values += [self.body(handler.body,dict(env)) for handler in node.handlers]
            self.body(node.finalbody,dict(env))
            return None
        elif isinstance(node,(ast.For,ast.While,ast.AsyncFor)):
            self.gap('LOOP_FLOW_UNRESOLVED',node,'Loop-dependent values/reachability are not proven')
            self.body(node.body,dict(env))
        elif isinstance(node,(ast.AugAssign,ast.Delete,ast.Match,ast.AsyncWith)):
            self.gap('STATEMENT_UNSUPPORTED',node,type(node).__name__+' requires review')
        elif isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Global,ast.Nonlocal,ast.Break,ast.Continue)):
            self.gap('STATEMENT_UNSUPPORTED',node,type(node).__name__+' requires review')
        return None

    @staticmethod
    def equal(a,b):
        if a is None or b is None:
            return a is b
        return a.kind==b.kind and a.kind in ('constant','module','symbol','function','client','json','response') and a.data==b.data

    def body(self, nodes, env):
        for node in nodes:
            value=self.statement(node,env)
            if isinstance(node,ast.Return) or value is not None:
                return value
        return None

    def expression(self, node, env):
        self._steps += 1
        if self._steps > 100000:
            raise ValueError('Static analysis instruction budget exceeded')
        if node is None:
            return UNKNOWN
        if isinstance(node,ast.Constant):
            return Value('constant',node.value,node,self.current_file)
        if isinstance(node,ast.Name):
            return env.get(node.id,UNKNOWN)
        if isinstance(node,ast.Dict):
            values={}
            for key,value in zip(node.keys,node.values):
                resolved=self.expression(value,env)
                if key is None:
                    if resolved.kind=='dict':
                        values.update(resolved.data)
                    else:
                        self.gap('DICT_UNPACK_UNRESOLVED',node,'Unknown dictionary expansion')
                else:
                    k=self.expression(key,env)
                    if k.kind=='constant' and isinstance(k.data,str):
                        values[k.data]=Value(resolved.kind,resolved.data,key,self.current_file)
                    else:
                        self.gap('DICT_KEY_UNRESOLVED',key,'Dictionary key is not a literal string')
            return Value('dict',values,node,self.current_file)
        if isinstance(node,(ast.List,ast.Tuple)):
            return Value('sequence',[self.expression(v,env) for v in node.elts],node,self.current_file)
        if isinstance(node,ast.JoinedStr):
            parts=[]
            for part in node.values:
                value=self.expression(part.value if isinstance(part,ast.FormattedValue) else part,env)
                parts.append(str(value.data) if value.kind=='constant' else '{?}')
            return Value('constant',''.join(parts),node,self.current_file)
        if isinstance(node,ast.BinOp) and isinstance(node.op,ast.Add):
            left,right=self.expression(node.left,env),self.expression(node.right,env)
            if left.kind==right.kind=='constant' and isinstance(left.data,str) and isinstance(right.data,str):
                return Value('constant',left.data+right.data,node,self.current_file)
            if (left.kind=='constant' and isinstance(left.data,str)) or (right.kind=='constant' and isinstance(right.data,str)):
                return Value('constant',(left.data if left.kind=='constant' else '{?}')+(right.data if right.kind=='constant' else '{?}'),node,self.current_file)
        if isinstance(node,ast.Attribute):
            value=self.expression(node.value,env)
            if value.kind in ('module','symbol'):
                qualified=value.data+'.'+node.attr
                return Value('function',qualified) if qualified in self.functions else Value('class',qualified) if qualified in self.classes else Value('symbol',qualified)
            if value.kind=='object':
                attrs=value.data['attributes']
                if node.attr in attrs:
                    return attrs[node.attr]
                method=self.classes[value.data['class']].get(node.attr)
                if method:
                    return Value('bound_function',(method,value))
            return Value('attribute',(value,node.attr),node,self.current_file)
        if isinstance(node,ast.Subscript):
            value,key=self.expression(node.value,env),self.expression(node.slice,env)
            if value.kind=='dict' and key.kind=='constant':
                return value.data.get(key.data,UNKNOWN)
            if value.kind=='json':
                return self.response_access(value,key,node)
        if isinstance(node,ast.Call):
            function=self.expression(node.func,env)
            args=[self.expression(arg,env) for arg in node.args]
            kwargs={key.arg:self.expression(key.value,env) for key in node.keywords if key.arg}
            if any(key.arg is None for key in node.keywords):
                self.gap('DYNAMIC_CALL_KEYWORDS',node,'Expanded call keywords are not fully resolved')
            return self.call(function,args,kwargs,node,env)
        if isinstance(node,ast.Await):
            self.gap('ASYNC_UNSUPPORTED',node,'Asynchronous consumer dataflow is outside this release')
            self.expression(node.value,env)
        elif isinstance(node,(ast.Lambda,ast.ListComp,ast.DictComp,ast.GeneratorExp)):
            self.gap('EXPRESSION_FLOW_UNRESOLVED',node,type(node).__name__+' is not interpreted')
        return UNKNOWN

    def invoke(self,key,args,kwargs,node):
        function=self.functions[key]
        if len(self.stack)>=self.max_depth or key in self.stack:
            self.gap('CALL_DEPTH_OR_RECURSION',node,'Local call chain exceeds configured supported depth')
            return UNKNOWN
        if isinstance(function.node,ast.AsyncFunctionDef):
            self.gap('ASYNC_UNSUPPORTED',node,'Async function '+key)
            return UNKNOWN
        old_file,old_function=self.current_file,self.current_function
        self.current_file,self.current_function=function.file,key
        self.stack.append(key)
        self._visited.add(key)
        try:
            env=dict(self.environments[function.module])
            parameters=function.node.args.posonlyargs+function.node.args.args
            defaults=[None]*(len(parameters)-len(function.node.args.defaults))+function.node.args.defaults
            for index,(parameter,default) in enumerate(zip(parameters,defaults)):
                env[parameter.arg]=args[index] if index<len(args) else kwargs.get(parameter.arg,self.expression(default,env) if default else UNKNOWN)
            for parameter,default in zip(function.node.args.kwonlyargs,function.node.args.kw_defaults):
                env[parameter.arg]=kwargs.get(parameter.arg,self.expression(default,env) if default else UNKNOWN)
            if function.node.args.vararg or function.node.args.kwarg:
                self.gap('VARIADIC_FUNCTION_UNRESOLVED',function.node,'Variadic local wrapper is outside the precise binding profile')
            return self.body(function.node.body,env) or UNKNOWN
        finally:
            self.stack.pop()
            self.current_file,self.current_function=old_file,old_function

    def call(self,function,args,kwargs,node,env):
        if function.kind=='function':
            return self.invoke(function.data,args,kwargs,node)
        if function.kind=='bound_function':
            key,obj=function.data
            return self.invoke(key,[obj]+args,kwargs,node)
        if function.kind=='class':
            obj=Value('object',{'class':function.data,'attributes':{}})
            initializer=self.classes[function.data].get('__init__')
            if initializer:
                self.invoke(initializer,[obj]+args,kwargs,node)
            return obj
        if function.kind=='symbol':
            name=function.data
            if name in ('requests.Session','requests.session','httpx.Client'):
                base=kwargs.get('base_url',Value('constant',''))
                return Value('client',{'library':'httpx' if name.startswith('httpx') else 'requests','base':base.data if base.kind=='constant' else '{?}'})
            if name=='httpx.AsyncClient':
                self.gap('ASYNC_UNSUPPORTED',node,'httpx.AsyncClient is not a synchronous adapter')
                return UNKNOWN
            for library in ('requests','httpx'):
                if name.startswith(library+'.') and name.split('.')[-1] in ('request','get','post','put','patch','delete','head','options'):
                    return self.http_call(library,name.split('.')[-1],args,kwargs,node,'')
            if name in ('os.getenv','os.environ.get'):
                return Value('constant','{?}',node,self.current_file)
            if name in ('importlib.import_module','builtins.eval','builtins.exec'):
                self.gap('DYNAMIC_PYTHON_UNRESOLVED',node,'Dynamic Python cannot be analyzed safely')
        if isinstance(node.func,ast.Name) and node.func.id in ('eval','exec','__import__','getattr'):
            self.gap('DYNAMIC_PYTHON_UNRESOLVED',node,'Dynamic lookup/import/execution is not performed')
        if function.kind=='attribute':
            value,name=function.data
            if value.kind=='client' and name in ('request','get','post','put','patch','delete','head','options'):
                return self.http_call(value.data['library'],name,args,kwargs,node,value.data['base'])
            if value.kind=='response' and name=='json':
                return Value('json',{'calls':value.data,'path':[]},node,self.current_file)
            if value.kind=='json' and name=='get' and args:
                return self.response_access(value,args[0],node)
            if value.kind=='dict' and name=='update' and args:
                if args[0].kind=='dict':
                    value.data.update(args[0].data)
                else:
                    self.gap('DICT_UPDATE_UNRESOLVED',node,'Unknown dictionary update')
                return UNKNOWN
            if value.kind=='constant' and isinstance(value.data,str) and name in ('rstrip','lstrip','strip'):
                if not args or (args[0].kind=='constant' and isinstance(args[0].data,str)):
                    return Value('constant',getattr(value.data,name)(args[0].data if args else None),node,self.current_file)
            if name in ('request','get','post','put','patch','delete') and value.kind=='unknown':
                self.gap('CLIENT_RECEIVER_UNRESOLVED',node,'HTTP-like call has an unresolved receiver')
        if any(v.kind in ('response','json') for v in args):
            self.gap('OPAQUE_RESPONSE_TRANSFORM',node,'Response crosses an unsupported callable')
        return UNKNOWN

    def match(self,method,url):
        import re
        source=urlsplit(url)
        matches=[]
        for op in self.operations.values():
            if op.method!=method:
                continue
            server_urls=[v.get('url','') for v in op.servers if isinstance(v,dict)] or ['']
            for server in server_urls:
                base=urlsplit(server)
                expected_path=base.path.rstrip('/')+op.path
                expression=re.escape(expected_path)
                expression=re.sub(r'\\\{[^{}]+\\\}',r'[^/]+',expression)
                supplied=source.path if source.scheme else url[url.find('/'):] if '/' in url else url
                path_matches=re.fullmatch(expression,supplied) is not None
                if not path_matches:
                    continue
                origin_known=bool(source.scheme and source.netloc and base.netloc)
                if origin_known and (source.scheme.lower(),source.netloc.lower())!=(base.scheme.lower(),base.netloc.lower()):
                    continue
                status='confirmed' if origin_known and '{?' not in source.netloc and '{' not in base.netloc else 'candidate'
                matches.append((op.key,status))
                break
        if len(matches)>1:
            matches=[(key,'candidate') for key,_ in matches]
        return matches

    def http_call(self,library,verb,args,kwargs,node,base):
        if verb=='request':
            method=kwargs.get('method',args[0] if args else UNKNOWN)
            url=kwargs.get('url',args[1] if len(args)>1 else UNKNOWN)
            method=method.data.upper() if method.kind=='constant' and isinstance(method.data,str) else None
        else:
            method=verb.upper()
            url=kwargs.get('url',args[0] if args else UNKNOWN)
        template=url.data if url.kind=='constant' and isinstance(url.data,str) else None
        if template is not None and base and not urlsplit(template).scheme:
            template=str(base).rstrip('/')+'/'+template.lstrip('/')
        matches=self.match(method,template) if method and template else []
        call_id=stable_id('call',[self.current_file,getattr(node,'lineno',1),getattr(node,'col_offset',0),method,template])
        row={'id':call_id,'library':library,'method':method,'url_template':template,'source':self.span(node),
             'function':self.current_function,'matched_operations':[k for k,_ in matches],
             'certainty':'confirmed' if len(matches)==1 and matches[0][1]=='confirmed' else 'candidate',
             'call_chain':list(self.stack)}
        self.calls[call_id]=row
        if not method or not template:
            self.gap('HTTP_TARGET_UNRESOLVED',node,'Method or URL could not be resolved statically')
        elif not matches:
            self.gap('HTTP_OPERATION_UNMATCHED',node,'Call does not match a declared integration operation')
        elif row['certainty']!='confirmed':
            self.gap('HTTP_ORIGIN_OR_OPERATION_AMBIGUOUS',node,'Origin/operation identity needs confirmation')
        payload=kwargs.get('json',UNKNOWN)
        for op,_ in matches:
            related=[c for c in self.changes if c['old_operation']==op]
            for change in related:
                if change['area']=='operation':
                    self.emit(change,row,node,'endpoint','Call targets a structurally changed operation')
                elif change['area'] in ('security','parameter'):
                    self.emit(change,row,node,'request_shape','Security or parameter change requires manual review','candidate')
                elif change['area']=='request':
                    if payload.kind!='dict':
                        self.gap('REQUEST_PAYLOAD_UNRESOLVED',node,'JSON payload fields cannot be traced')
                        self.emit(change,row,node,'request_shape','Potential request impact; payload unresolved','candidate')
                    elif change['old_field']:
                        value=payload
                        for part in change['old_field']:
                            value=value.data.get(part,UNKNOWN) if value.kind=='dict' else UNKNOWN
                        if value is not UNKNOWN and value.node is not None:
                            self.emit(change,row,value.node,'request_field','Literal request key reaches this HTTP call',file=value.file)
                    elif change['kind']=='request_field_added':
                        self.emit(change,row,node,'request_shape','New request field may require application input','candidate')
        return Value('response',[call_id],node,self.current_file)

    def response_access(self,value,key,node):
        if key.kind!='constant' or not isinstance(key.data,str):
            self.gap('RESPONSE_KEY_UNRESOLVED',node,'Dynamic response key cannot be followed')
            return UNKNOWN
        access=value.data['path']+[key.data]
        for call_id in value.data['calls']:
            call=self.calls.get(call_id)
            if not call:
                continue
            for change in self.changes:
                if change['old_operation'] in call['matched_operations'] and change['area'].startswith('response:') and change['old_field']==access:
                    self.emit(change,call,node,'response_field','Response JSON access flows from this HTTP operation')
        return Value('json',{'calls':value.data['calls'],'path':access},node,self.current_file)

    def emit(self,change,call,node,kind,detail,certainty=None,file=None):
        source=self.span(node,file)
        key=stable_id('usage',[change['id'],call['id'],source['path'],source['start_line'],source['start_column'],kind])
        self.usages[key]={'id':key,'change_ids':[change['id']],'operation':change['old_operation'],
            'kind':kind,'source':source,'certainty':certainty or call['certainty'],
            'call_id':call['id'],'call_chain':list(self.stack) or call['call_chain'],'detail':detail}

    def run(self):
        # Prefer caller roots; then inspect any function not reached through a root.
        called=set()
        for function in self.functions.values():
            env=self.environments[function.module]
            for node in ast.walk(function.node):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
                    target=env.get(node.func.id,UNKNOWN)
                    if target.kind=='function':
                        called.add(target.data)
        ordered=sorted(set(self.functions)-called)+sorted(called)
        for key in ordered:
            if key in self._visited:
                continue
            function=self.functions[key]
            self.current_file,self.current_function=function.file,key
            args=[]
            if function.owner:
                obj=Value('object',{'class':function.owner,'attributes':{}})
                initializer=self.classes[function.owner].get('__init__')
                if initializer and key!=initializer:
                    self.invoke(initializer,[obj],{},function.node)
                args=[obj]
            self.invoke(key,args,{},function.node)
        for module,(path,tree) in self.modules.items():
            self.current_file,self.current_function=path,'<module>'
            for node in tree.body:
                if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef,ast.Import,ast.ImportFrom,ast.Assign,ast.AnnAssign)):
                    self.statement(node,dict(self.environments[module]))
        return {'call_sites':sorted(self.calls.values(),key=lambda r:(r['source']['path'],r['source']['start_line'],r['id'])),
                'usages':sorted(self.usages.values(),key=lambda r:(r['source']['path'],r['source']['start_line'],r['id'])),
                'coverage_gaps':sorted(self.gaps.values(),key=lambda r:(r['source']['path'],r['source']['start_line'],r['code'])),
                'files_parsed':len(self.modules),'functions_inspected':len(self._visited)}
