# 🔬 Investigación: Sistema de Efectos para Rust

## Análisis de viabilidad, estado del arte, y propuesta de camino técnico

**Autor:** Investigación independiente  
**Fecha:** 22 de diciembre de 2026  
**Estado:** Documento de investigación

---

## Tabla de Contenidos

1. [Resumen Ejecutivo](#1-resumen-ejecutivo)
2. [El Problema: Por Qué Rust Necesita Esto](#2-el-problema)
3. [Estado del Arte en Diciembre 2026](#3-estado-del-arte)
4. [Lo Que Rust Ya Tiene (y no sabe)](#4-lo-que-rust-ya-tiene)
5. [Los Intentos Fallidos y Por Qué Fallaron](#5-intentos-fallidos)
6. [Análisis de Otros Lenguajes](#6-otros-lenguajes)
7. [Arquitectura Propuesta: Cómo Podría Hacerse](#7-arquitectura-propuesta)
8. [El Compilador Por Dentro: Dónde Tocar](#8-el-compilador-por-dentro)
9. [Plan de Implementación Incremental](#9-plan-incremental)
10. [Riesgos y Problemas Abiertos](#10-riesgos)
11. [Conclusión: ¿Es Posible?](#11-conclusion)

---

## 1. Resumen Ejecutivo

**Rust tiene un sistema de efectos implícito pero no tiene uno explícito ni genérico.**

Hoy, `async`, `const`, `unsafe`, `try` (vía `?`), y `gen` (nightly) son **efectos** que modifican
el comportamiento de las funciones. Pero Rust no puede expresar una función genérica sobre estos efectos.
Esto fuerza duplicación masiva de APIs: `map` vs `async_map` vs `try_map` vs `async_try_map`.

La iniciativa de **Keyword Generics** (renombrada a **Effects Initiative**) lleva activa desde 2022
pero está **efectivamente estancada**: el repo tiene ~2 años sin commits significativos, el tracking
issue original fue cerrado, y la comunidad la considera muerta.

Sin embargo, Yosh Wuyts (uno de los líderes) ha publicado **6 posts de diseño solo en 2026**, incluyendo
una propuesta completa con keywords `eff`, `with`, y `.do`. Esto sugiere que el diseño avanza en la
teoría aunque no en la implementación.

**Mi análisis concluye que sí es posible, pero requiere una estrategia radicalmente diferente
a la que se ha intentado.** En vez de un sistema de efectos completo top-down, propongo un camino
bottom-up que extiende el mecanismo `HostEffect` que ya existe en el compilador para const traits.

---

## 2. El Problema: Por Qué Rust Necesita Esto {#2-el-problema}

### 2.1 La Explosión Combinatoria

Con N efectos, necesitas 2^N variantes de cada API:

| Efectos combinados | Variante necesaria |
|---|---|
| — | `fn map(f: F)` |
| async | `fn async_map(f: F)` |
| try | `fn try_map(f: F)` |
| gen | `fn gen_map(f: F)` |
| async + try | `fn async_try_map(f: F)` |
| async + gen | `fn async_gen_map(f: F)` |
| try + gen | `fn try_gen_map(f: F)` |
| async + try + gen | `fn async_try_gen_map(f: F)` |

Eso son **8 variantes** de un solo método con solo 3 efectos. Con 5 efectos son 32.

Según el análisis de Wuyts sobre la stdlib de Rust 1.70:
- **~75%** de la stdlib interactúa con el efecto `const`
- **~65%** interactúa con `async`
- **~30%** interactúa con `try`
- **Cerca del 100%** interactúa con al menos uno
- **~50%** interactúa con dos o más

### 2.2 El "Sandwich Problem"

```rust
// Esto no compila - f no es async, pero necesitamos .await dentro
vec.iter().map(|x| async_operation(x).await).collect()

// Solución hoy: duplicar la API
vec.iter().async_map(|x| async_operation(x).await).collect()
```

Cuando un tipo genérico `T` se pasa a una operación que no soporta su efecto, el código no compila.
Esto pasa constantemente con closures en `Iterator`, `Option::map`, `Result::map`, etc.

### 2.3 El Coste Real

No es solo estética. Es un problema de **ecosistema**:

- `tokio::fs::read` vs `std::fs::read` — duplicación real
- `async-std` vs `std` — crates enteros duplicados
- `fallible_iterator` — crate separado para iteradores que pueden fallar
- `futures::stream` vs `std::iter` — APIs paralelas incompatibles

Los usuarios de Rust deben elegir un "color" al empezar un proyecto y vivir con las consecuencias.

---

## 3. Estado del Arte en Diciembre 2026 {#3-estado-del-arte}

### 3.1 La Iniciativa Oficial: Keyword Generics / Effects Initiative

| Hito | Fecha | Estado |
|---|---|---|
| Anuncio de la iniciativa | Jul 2022 | ✅ |
| Charter aprobado | 2022 | ✅ |
| Fase experimental completada | 2023 | ✅ |
| Draft RFCs iniciados | 2023-2024 | 🦀 En progreso |
| Tracking issue cerrado (#102090) | Feb 2024 | ⚠️ Reemplazado |
| Feature `effects` mergeada en `const_trait_impl` | Nov 2024 | ✅ |
| Commits recientes en effects-initiative repo | ~2024 | ❌ Estancado |
| Design meeting de lang-team sobre effect-generic traits | Aug 2024 | ✅ |
| Publicaciones de Yosh Wuyts (diseño teórico) | Mar-Dic 2026 | 🦀 Activo |

**Diagnóstico:** El diseño teórico avanza (Yosh Wuyts publica activamente). La implementación
en el compilador está estancada. El equipo pivotó a "const traits" como caso base.

### 3.2 Const Traits: El Caballo de Troya

La implementación actual más relevante es **const traits**, que usa un mecanismo llamado
`HostEffect` internamente. Esto es, de facto, un sistema de efectos para un solo efecto (const).

**Estado actual de const traits (diciembre 2026):**
- RFC rust-lang/rfcs#4008 abierta en octubre 2026
- Sintaxis consensuada: `[const] Trait` para bounds, `impl const Trait` para impls
- `const trait Trait {}` para declaraciones
- Libstd re-constificación en progreso
- Bloqueante: falta soporte para `dyn [const] Trait`
- Contribuidores activos: fee1-dead, compiler-errors, oli-obk

### 3.3 Publicaciones de Yosh Wuyts en 2026

| Fecha | Título | Contribución clave |
|---|---|---|
| Mar 5 | A Grand Vision for Rust | Marco: effects + substructural types + refinement types |
| Mar 20 | A With-Based Effect Notation | Keywords `eff`, `with`, `.do` para efecto genéricos |
| May 23 | Why Effects? | Efectos = implicit args + typed coroutines + primitives |
| Jul 15 | Capture Clauses as Effects | `own`, `move`, `ref` como efectos en closures |
| Oct | The Missing Future State | Problemas del estado de máquina de futuros |
| Nov | A By-Based Delegation Notation | Delegación como efecto |
| Dec | Linear Types Assume Convergence | Tipos lineales y terminación |

---

## 4. Lo Que Rust Ya Tiene (y no sabe) {#4-lo-que-rust-ya-tiene}

### 4.1 Efectos Existentes

Rust ya tiene 5 efectos, en varios estados de madurez:

| Efecto | Keyword | Estable | Tipo Carrier | Forwarding |
|---|---|---|---|---|
| **async** | `async fn` | ✅ | `impl Future<Output=T>` | `.await` |
| **const** | `const fn` | ✅ (parcial) | — (uncarried) | — |
| **unsafe** | `unsafe fn` | ✅ | — (uncarried) | `unsafe {}` |
| **try** | — | ❌ nightly | `impl Try<Output=T>` | `?` |
| **gen** | — | ❌ nightly | `impl Iterator<Item=T>` | `yield` |

### 4.2 Carried vs Uncarried

Distinción fundamental de Wuyts:

- **Carried effects** (`async`, `try`, `gen`): se desugarizan a un tipo en el sistema de tipos.
  `async fn foo() -> T` realmente retorna `impl Future<Output=T>`.
  
- **Uncarried effects** (`const`, `unsafe`): no producen un tipo, solo comunican información
  al compilador. `const fn` no cambia la firma, solo restringe lo que el cuerpo puede hacer.

### 4.3 La Composición de Efectos es Order-Independent

Cuando se combinan carried effects, el orden de composición está fijado:

```
async + try → impl Future<Output = Result<T, E>>
                        (Future of Result, NOT Result of Future)
```

Esto fue decidido al estabilizar `async/.await`. La implicación es que los efectos
forman un **conjunto**, no una secuencia.

### 4.4 El Mecanismo HostEffect en el Compilador

El compilador ya tiene infraestructura para un efecto genérico, aunque limitado a `const`:

```
// Internamente, el compilador maneja:
HostEffectPredicate {
    trait_ref: TraitRef,       // e.g., T: Default
    constness: HostPolarity,   // Maybe | Const
}
```

- `T: [const] Trait` → `HostEffect(T: Trait, Maybe)` en `const_conditions`
- `T: const Trait` → `HostEffect(T: Trait, Const)` en `predicates_of`
- Se verifica en HIR vía `FnCtxt::enforce_context_effects`
- Se re-valida en MIR vía `Checker::revalidate_conditional_constness`
- El trait solver (old + new) tiene código para resolver `HostEffect` goals

**Esta es la pieza más importante**: ya existe un mecanismo para "un predicado que depende
del contexto de la función llamante". Extenderlo a otros efectos es el camino más viable.

---

## 5. Los Intentos Fallidos y Por Qué Fallaron {#5-intentos-fallidos}

### 5.1 Generic Effect Parameters (2022-2024)

**Idea:** Añadir un parámetro genérico de efecto a los traits.

```rust
// Hipotético
trait Iterator<effect E> {
    type Item;
    fn next(&mut self) -> Option<Self::Item> with E;
}
```

**Por qué falló:**
1. **Coherence explosion**: Con un parámetro de efecto, el trait solver no podía disambiguar
   entre `impl Iterator<async>` e `impl Iterator<sync>`. Las reglas de coherencia de Rust
   asumen que los parámetros genéricos son tipos, no efectos.
   
2. **Ambigüedad en selección de impls**: "Past attempts led to a sharp increase in
   ambiguous trait resolution that proved unworkable" (design doc, junio 2025).
   
3. **No hay noción de "conjunto de efectos"** en el compilador. Añadir una es invasivo.

### 5.2 El Enfoque Bool-Generic (2023)

**Idea:** Usar un `const bool` para representar si el efecto está activo.

```rust
trait Foo<const ASYNC: bool> {
    fn bar(&self);
}
```

**Por qué falló:**
- Demasiado hacky, no escala a múltiples efectos
- No integra con la sintaxis del lenguaje
- La ergonomía es terrible para el usuario

### 5.3 Associated Type Effects (2024)

**Idea:** Usar associated types para carrier el efecto.

**Por qué falló:**
- No resuelve el problema de los uncarried effects (`const`, `unsafe`)
- Complejidad de implementación sin beneficio proporcional
- El design meeting de agosto 2024 recomendó cambiar de dirección

### 5.4 Lección Clave

> "Limit effects to 'predicates' applied to traits – no generic effect parameters
> or naming of effects. This allows us to implement the checks by manipulating
> what predicates are considered in the environment and what impls are considered."
> — Design document, junio 2025

**La solución viable no es parametrizar traits por efecto, sino extender el sistema
de predicados para que el contexto determine qué variante se usa.**

---

## 6. Análisis de Otros Lenguajes {#6-otros-lenguajes}

### 6.1 Koka (Microsoft Research)

**Modelo:** Row-polymorphic effect system con algebraic effect handlers.

```koka
fun safe-divide(x: int, y: int) : throw int
  if y == 0 then throw("division by zero")
  else x / y

fun catch(action: () -> <throw|e> a, handler: (string) -> e a) : e a
  with ctl throw(msg) handler(msg)
  action()
```

**Compilación (evidence passing):**
- Cada efecto se pasa como un "evidence vector" implícito a cada función
- Cuando el tipo de efecto se conoce en compilación → lookup en O(1) por índice
- Operaciones tail-resumptive (`fun`) → llamada directa, como vtable dispatch
- Operaciones generales (`ctl`) → captura de stack + yield

**Rendimiento:**
- Evidence passing: ~2x más rápido que búsqueda runtime
- Benchmarks: hasta 76x más rápido en nqueens vs implementaciones naive
- Tail-resumptive: coste similar a virtual method call

**Relevancia para Rust:**
- ✅ Evidence passing puede ser zero-cost en Rust (monomorphización elimina el vector)
- ✅ Tail-resumptive operations mapean perfectamente a coroutine frames de Rust
- ❌ Koka es GC'd, full algebraic handlers requieren captura de continuaciones que
  Rust no puede hacer sin heap allocation

### 6.2 Effekt (Scala-based research language)

**Modelo:** Capability-based effects (effects as capabilities in scope).

```effekt
def safeDiv(x: Int, y: Int): Int / { Exc } =
  if (y == 0) do raise("division by zero")
  else x / y
```

- Usa **second-class capabilities** en vez de row polymorphism
- No necesita polimorfismo de efecto porque el handler está en scope
- Más cercano a lo que Yosh Wuyts propone con `with`

**Relevancia para Rust:**
- ✅ El modelo de capabilities encaja con Rust (scope-based, no GC needed)
- ✅ Más simple que Koka para un subset práctico
- ⚠️ Menos poderoso (no soporta multi-shot continuations nativamente)

### 6.3 OCaml 5

**Modelo:** Algebraic effects + multicore runtime.

- Implementa efectos en el runtime con fiber-based scheduling
- Permite yield/resume con captura de continuación real
- **Problemático:** multi-shot effects rompen mutabilidad segura

**Relevancia para Rust:**
- ❌ El modelo runtime no es zero-cost
- ❌ Multi-shot continuations son incompatibles con ownership
- ✅ Demuestra que single-shot es suficiente para la mayoría de casos

### 6.4 Paper: "Affect" (POPL 2025)

**"Affect: An Affine Type and Effect System"** — paper directamente relevante.

Presenta un sistema de tipos y efectos que usa **tipos afines** (como Rust) para
trackear si las continuaciones se usan una vez (one-shot) o múltiples (multi-shot).

- Usa el tipo `Cell` de Rust como inspiración para trackear uso
- Demuestra que ownership + effects es viable formalmente
- Probado con Iris separation logic en Coq

**Esto es el fundamento teórico que necesitaríamos.**

### 6.5 Paper: "OBEff" (PPL 2026)

**"Towards Borrowable Ownership Types with Algebraic Effect Handlers"**

Integra directamente ownership estilo Rust con algebraic effect handlers.
Aborda los dos desafíos principales:

1. Continuaciones capturan variables libres → tracking de capturas con ownership
2. Control flow no-local con regiones locales → integración con borrow checker

---

## 7. Arquitectura Propuesta: Cómo Podría Hacerse {#7-arquitectura-propuesta}

### 7.1 Principio Director: Extender, No Reemplazar

En vez de crear un sistema de efectos separado del sistema de tipos, **extender
el mecanismo HostEffect existente** para soportar más efectos.

```
// Hoy (solo const):
HostEffectPredicate { trait_ref, constness: Maybe | Const }

// Propuesta: generalizar a N efectos
EffectPredicate { trait_ref, effect_kind: EffectKind, polarity: Maybe | Always }

enum EffectKind {
    Const,    // ya implementado
    Async,    // nuevo
    Try,      // nuevo
    Gen,      // nuevo
    Unsafe,   // nuevo (futuro)
}
```

### 7.2 Estrategia de Lowering Universal

Basado en el análisis de Abubalay ("A universal lowering strategy for control effects in Rust", 2024):

**Principio:** todos los carried effects (async, try, gen) se bajan a **un solo coroutine frame**
con un enum de retorno que tiene variantes por efecto, en vez de apilar frames separados.

```rust
// Lo que el usuario escribe:
fn process(items: &[Item]) -> Result<Vec<Output>> with async + try {
    let mut results = Vec::new();
    for item in items {
        let output = transform(item).do?;  // .do aplica async, ? aplica try
        results.push(output);
    }
    Ok(results)
}

// Lo que el compilador genera (conceptual):
// UN solo coroutine frame, NO dos anidados
enum ProcessState {
    Start,
    AwaitTransform { items_remaining: ..., partial_results: ..., transform_fut: ... },
    Complete,
}

impl ProcessState {
    // El poll/resume combina async + try en un solo dispatch
    fn resume(&mut self, cx: &mut Context) -> EffectResult<Vec<Output>> {
        // EffectResult = Ready(Ok(T)) | Ready(Err(E)) | Pending
    }
}
```

**Por qué esto importa:** apilar frames separados (un coroutine para async, otro para try)
multiplica las allocations y los dispatch calls. Un frame unificado es zero-cost.

### 7.3 Tres Niveles de Integración

#### Nivel 1: Effect Predicates (Mínimo viable — extiende const traits)

Generalizar `HostEffect` a `EffectPredicate` para todos los efectos.
No cambia la sintaxis de forma visible, pero permite al compiler razonar
sobre "esta función se puede llamar en contexto X".

```rust
// Sintaxis idéntica a const traits pero para async:
async trait AsyncRead {
    async fn read(&mut self, buf: &mut [u8]) -> io::Result<usize>;
}

// Impl que es "maybe async" - funciona en ambos contextos
impl [async] Read for MyType {
    fn read(&mut self, buf: &mut [u8]) -> io::Result<usize> { ... }
}
```

#### Nivel 2: Effect-Generic Bounds (Mediano — keyword generics light)

Permitir bounds que son genéricos sobre un efecto:

```rust
fn process<I, F>(iter: I, f: F) -> Vec<R>
where
    I: [async] Iterator,        // "maybe async" iterator
    F: [async] FnMut(I::Item) -> R,  // "maybe async" closure
{
    iter.map(f).collect()   // funciona tanto sync como async
}
```

#### Nivel 3: Effect Notation Completa (Visión final — with/eff/.do)

La propuesta completa de Wuyts:

```rust
fn process(items: &[Item]) -> Vec<Output> with eff E {
    items.iter()
         .map(|x| transform(x).do)
         .collect()
}

// Instanciado como sync:
let result = process(&items);

// Instanciado como async:
let result = process(&items).await;
```

### 7.4 Composición de Effects

Los efectos se componen como un **conjunto** (no una secuencia):

```
{async, try}  →  impl Future<Output = Result<T, E>>
{async, gen}  →  impl AsyncIterator<Item = T>  (= Stream)
{try, gen}    →  impl FallibleIterator<Item = T, Error = E>
{async, try, gen} → impl AsyncFallibleIterator<Item = T, Error = E>
```

La regla de composición:
1. `gen` es el outermost wrapper (produce múltiples valores)
2. `async` es el siguiente (cada valor puede suspender)
3. `try` es el innermost (cada valor puede fallar)

Esto da el tipo: `impl Iterator<Item = Poll<Result<T, E>>>` simplificado.

### 7.5 Monomorphización de Efectos

Cuando un efecto se resuelve concretamente:

```rust
// Genérico:
fn foo<T: [async] Read>(reader: &mut T) -> Vec<u8> { ... }

// Instanciado como sync → genera:
fn foo_sync<T: Read>(reader: &mut T) -> Vec<u8> { ... }

// Instanciado como async → genera:
async fn foo_async<T: AsyncRead>(reader: &mut T) -> Vec<u8> { ... }
```

**El compilador genera dos versiones** via monomorphización, igual que con genéricos de tipo.
El coste de compilación es el mismo que el de cualquier otro genérico.

---

## 8. El Compilador Por Dentro: Dónde Tocar {#8-el-compilador-por-dentro}

### 8.1 Pipeline de Compilación de Rust (relevante)

```
Source → AST → HIR → THIR → MIR → (optimizations) → LLVM IR → machine code
              ↑         ↑       ↑
              │         │       └── coroutine → state machine transform
              │         └────────── type checking, trait solving
              └──────────────────── desugaring (async → coroutine)
```

### 8.2 Componentes a Modificar

#### A. Parser + AST (`rustc_parse`, `rustc_ast`)

Mínimo para Nivel 1-2. Extender la sintaxis para:
- `[async]` en bounds (análogo a `[const]`)
- `async trait` declarations (análogo a `const trait`)

#### B. HIR Lowering (`rustc_ast_lowering`)

- `lower_trait_bound`: extender para reconocer `[async]` como efecto
- `make_async_expr`: ya existe, generalizar a "make_effectful_expr"
- Nuevo: `lower_effect_bound` que produce `EffectPredicate`

#### C. Type System (`rustc_middle::ty`)

```rust
// Extender el predicado existente:
// De:
pub struct HostEffectPredicate<'tcx> {
    pub trait_ref: TraitRef<'tcx>,
    pub constness: HostPolarity,  // Maybe | Const
}

// A:
pub struct EffectPredicate<'tcx> {
    pub trait_ref: TraitRef<'tcx>,
    pub effect: EffectKind,       // Const | Async | Try | Gen
    pub polarity: EffectPolarity, // Maybe | Always | Never
}
```

#### D. Trait Solver (`rustc_trait_selection`, `rustc_next_trait_solver`)

Los archivos clave:
- `traits/effects.rs` — resolver HostEffect (old solver)
- `solve/effect_goals.rs` — resolver HostEffect (new solver)

Extender para manejar `EffectKind::Async`, etc.:
- `evaluate_effect_obligation` → match en `effect.kind`
- Buscar `impl [async] Trait for Type` como candidato
- Las reglas de prueba son análogas a const:
  1. Match contra param-env
  2. Match contra impl con el efecto correcto
  3. Built-in impls (e.g., todas las closures son "maybe async")

#### E. MIR Transform (`rustc_mir_transform::coroutine`)

La pieza crítica para carried effects. Hoy hay un pass `coroutine_resume` que
transforma async bodies en state machines.

**Propuesta:** generalizar este pass para manejar múltiples efectos en un solo frame:

```
// Hoy: un coroutine frame = un efecto
async fn foo() → CoroutineFrame<FutureTrait>

// Propuesta: un coroutine frame = N efectos combinados
fn foo() with async + try → CoroutineFrame<CombinedEffectTrait>
```

Esto es el "universal lowering" de Abubalay: en vez de apilar transforms, combinar
todas las suspension points + early returns + yields en un solo enum de estados.

### 8.3 Queries del Compilador Nuevas/Extendidas

```rust
// Existente - extender:
fn const_conditions(def_id) -> &[HostEffectPredicate]
// → 
fn effect_conditions(def_id) -> &[EffectPredicate]

// Nuevo:
fn effect_kind(def_id) -> EffectSet  // qué efectos tiene esta función
fn carried_effect_type(def_id) -> Ty  // el tipo carrier (Future, Result, Iterator...)
fn effect_composition(effects: EffectSet) -> ComposedType  // cómo se componen
```

---

## 9. Plan de Implementación Incremental {#9-plan-incremental}

### Fase A: Generalización de HostEffect (3-6 meses)

**Objetivo:** Que el compilador pueda razonar sobre más de un efecto.

1. Renombrar `HostEffectPredicate` a `EffectPredicate`
2. Añadir `EffectKind::Async` al enum
3. Extender el trait solver para resolver `EffectPredicate(async)`
4. Gate todo bajo `#![feature(effect_generics)]`
5. **No cambiar sintaxis visible todavía** — usar atributos internos

**Criterio:** `#[effect(async)] trait Foo { fn bar(&self); }` compila en nightly.

### Fase B: Sintaxis [async] en Bounds (3-6 meses)

**Objetivo:** El usuario puede escribir `T: [async] Trait`.

1. Parser: reconocer `[async]` como modificador de bound
2. HIR lowering: convertir a `EffectPredicate(T: Trait, Async, Maybe)`
3. Type checking: verificar que el body cumple las condiciones
4. Monomorphización: generar variante sync cuando effect = Not, async cuando effect = Always

**Criterio:** 
```rust
#![feature(effect_generics)]
fn foo<T: [async] Read>(r: &mut T) -> Vec<u8> { ... }
// compila y genera ambas variantes
```

### Fase C: Universal Lowering (6-12 meses)

**Objetivo:** Un solo coroutine frame para múltiples efectos.

1. Extender `EffectKind` con `Try` y `Gen`
2. Modificar `coroutine_resume` para combinar efectos en un frame
3. Implementar composición de carried types

**Criterio:**
```rust
#![feature(effect_generics)]
fn foo() with async + try -> Result<T, E> { ... }
// genera un solo state machine, no frames anidados
```

### Fase D: Effect Notation (`with` keyword) (6-12 meses)

**Objetivo:** La sintaxis completa de Wuyts.

1. Keyword `with` para declarar efectos en funciones/closures/blocks
2. `.do` como operador universal de forwarding
3. `eff` para effect aliases y genéricos

**Criterio:** La sintaxis final compila y funciona en nightly.

### Fase E: Stdlib Integration (12+ meses)

**Objetivo:** Los traits de la stdlib son effect-generic.

1. `Iterator` → `[async] [try] Iterator`
2. `Read`/`Write` → effect-generic
3. `Fn`/`FnMut`/`FnOnce` → effect-generic
4. `Debug`/`Display` → effect-generic

**Criterio:** No más `AsyncRead`, `AsyncIterator` como traits separados.

---

## 10. Riesgos y Problemas Abiertos {#10-riesgos}

### 🔴 Riesgo Alto

1. **Coherence rules**: Añadir un eje de parametrización (efectos) a los traits
   puede romper la coherencia. Necesitamos reglas claras de que `impl [async] Trait`
   e `impl Trait` no sean conflictivos sino complementarios.

2. **Compilación lenta**: Monomorphización de efectos multiplica el código generado.
   Si una función es genérica sobre 3 efectos, el compilador podría generar 8 variantes.
   Necesitamos lazy instantiation (solo generar lo que se usa).

3. **Backwards compatibility**: `Iterator::next` retorna `Option<T>`.
   Cambiar a `[async] Iterator` donde next retorna `Poll<Option<T>>` en contexto async
   podría romper código existente si no se hace con ediciones.

### 🟡 Riesgo Medio

4. **Complejidad del trait solver**: El new-gen solver ya es complejo.
   Añadir resolución de efectos multiplica los caminos de prueba.

5. **Interacción con lifetime elision**: En `async fn`, los lifetimes se capturan
   implícitamente. Con effect generics, ¿se capturan o no cuando el efecto es "maybe"?

6. **dyn dispatch**: `dyn [async] Trait` necesita un vtable diferente según el efecto.
   Esto interactúa con el trabajo en curso de `dyn async Trait`.

### 🟢 Riesgo Bajo (Resuelto en la Literatura)

7. **Composición de carried effects**: Koka resolvió esto hace años con row types.
   Podemos usar reglas fijas de composición.

8. **One-shot continuations**: El paper "Affect" demuestra que affine types + effects
   funciona. Rust ya es affine, así que single-shot es natural.

---

## 11. Conclusión: ¿Es Posible? {#11-conclusion}

### Sí, pero no como se ha intentado hasta ahora.

La iniciativa oficial fracasó porque intentó resolver el problema completo top-down.
El enfoque viable es **bottom-up, incremental, construyendo sobre const traits**:

```
const traits (funciona hoy)
    → EffectPredicate generalizado (Fase A)
        → [async] bounds (Fase B)  
            → universal lowering (Fase C)
                → with notation (Fase D)
                    → stdlib integration (Fase E)
```

### ¿Qué necesita?

| Recurso | Estimación |
|---|---|
| **Contribuidores con experiencia en rustc** | 2-3 personas |
| **Tiempo para Fase A (viable mínimo)** | 3-6 meses |
| **Tiempo para Fase A-C (práctico)** | 12-18 meses |
| **Tiempo para Fase A-E (completo)** | 2-4 años |
| **RFC formal necesario antes de** | Fase B |
| **Mentor del lang team necesario** | Sí (Niko Matsakis, TC, o lcnr) |

### ¿Por dónde empezar concretamente?

1. **Estudiar** `compiler/rustc_trait_selection/traits/effects.rs` y
   `compiler/rustc_next_trait_solver/solve/effect_goals.rs` a fondo.
   Son ~700 líneas cada uno. Ahí está el mecanismo base.

2. **Fork rustc** y prototipar `EffectKind::Async` como variante del
   `HostEffectPredicate` existente. Ver qué rompe.

3. **Escribir un pre-RFC** basado en este análisis y presentarlo
   en el Zulip `t-lang/effects`.

4. **Contactar** fee1-dead (implementador principal de const traits)
   y Yosh Wuyts (diseñador de la notación de efectos).

### La oportunidad

Este es uno de los problemas abiertos más impactantes de Rust. Quien lo resuelva
cambiará fundamentalmente cómo se escribe Rust para los próximos 20 años.
El fundamento teórico existe (Koka, Affect, OBEff). La infraestructura en el
compilador existe (HostEffect). Lo que falta es alguien que conecte ambos mundos.

---

## Referencias

### Implementación en Rust
- [Keyword Generics Initiative](https://rust-lang.github.io/effects-initiative/)
- [PR #131985: Represent trait constness as a distinct predicate](https://github.com/rust-lang/rust/pull/131985)
- [PR #132479: Merge effects into const_trait_impl](https://github.com/rust-lang/rust/pull/132479)
- [Design document: const traits + target features (Jun 2025)](https://hackmd.io/@rust-lang-team/ryn6RBgVel)
- [Const traits goal tracking](https://github.com/rust-lang/goals/issues/106)
- [effects.rs (old solver)](https://doc.rust-lang.org/nightly/nightly-rustc/src/rustc_trait_selection/traits/effects.rs.html)
- [effect_goals.rs (new solver)](https://doc.rust-lang.org/nightly/nightly-rustc/src/rustc_next_trait_solver/solve/effect_goals.rs.html)
- [rustc-dev-guide: Const traits and const condition checking](https://rustc-dev-guide.rust-lang.org/effects.html)

### Diseño y Teoría
- [Yosh Wuyts: A Grand Vision for Rust (Mar 2026)](https://blog.yoshuawuyts.com/a-grand-vision-for-rust)
- [Yosh Wuyts: A With-Based Effect Notation (Mar 2026)](https://blog.yoshuawuyts.com/a-with-based-effect-notation/)
- [Yosh Wuyts: Why Effects? (May 2026)](https://blog.yoshuawuyts.com/why-effects)
- [Yosh Wuyts: Capture Clauses as Effects (Jul 2026)](https://blog.yoshuawuyts.com/capture-clauses-as-effects/)
- [Abubalay: A universal lowering strategy for control effects in Rust (Jan 2024)](https://www.abubalay.com/blog/2024/01/14/rust-effect-lowering)
- [Effect-Generic Bounds and Functions (initiative explainer)](https://rust-lang.github.io/effects-initiative/explainer/effect-generic-bounds-and-functions.html)
- [Extending Rust's Effect System (RustConf 2023)](https://blog.yoshuawuyts.com/extending-rusts-effect-system/)
- [Effects in Rust (and Koka) — Aloso (Oct 2025)](https://aloso.foo/blog/2025-10-10-effects/)

### Papers Académicos
- [Generalized Evidence Passing for Effect Handlers (ICFP 2021)](https://www.microsoft.com/en-us/research/wp-content/uploads/2021/08/genev-icfp21.pdf)
- [Effect Handlers, Evidently (ICFP 2020)](https://www.microsoft.com/en-us/research/wp-content/uploads/2020/07/evidently-5f0b7dbc1a998.pdf)
- [Affect: An Affine Type and Effect System (POPL 2025)](https://dl.acm.org/doi/10.1145/3704841)
- [OBEff: Borrowable Ownership + Effect Handlers (PPL 2026)](https://prg.comp.isct.ac.jp/papers/pdf/ppl2026-peien.pdf)
- [Modal Effect Types (arXiv 2024)](https://arxiv.org/abs/2407.11816)
- [Sound and Complete Type Inference for Closed Effect Rows (TFP 2022)](https://prg.comp.isct.ac.jp/papers/pdf/tfp2022inference.pdf)

### Compilador de Rust (internos)
- [Async desugaring: lowering wiki](https://wiki.cont.run/lowering-async-await-in-rust/)
- [Coroutine closures dev guide](https://rustc-dev-guide.rust-lang.org/coroutine-closures.html)
- [MIR coroutine transform (source)](https://github.com/rust-lang/rust/blob/master/compiler/rustc_mir_transform/src/coroutine/mod.rs)
- [State machine transform explained (Tweede golf, 2026)](https://tweedegolf.nl/en/blog/237/async-rust-never-left-the-mvp-state/)
- [Zero-cost async verification](https://swatinem.de/blog/zero-cost-async/)
