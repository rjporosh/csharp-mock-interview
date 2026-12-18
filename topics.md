# C# mock interview bank

Source of truth for topic and angle selection. The picker reads only the two
tables below; any other prose is ignored. `levels` is a comma-separated list of
`junior`, `mid`, `senior`, or `all`. Booleans are `yes`/`no`.

`runnable: no` marks topics a console run cannot reliably demonstrate (timing,
GC, races, profiling, tooling); they never get the `predict-output` angle.

## Topics

| id | topic | levels | runnable |
|----|-------|--------|----------|
| value-vs-reference | Value types vs reference types | all | yes |
| string-immutability | Strings: immutability, interning, StringBuilder | junior, mid | yes |
| boxing-unboxing | Boxing and unboxing | junior, mid | yes |
| nullable-reference-types | Nullable reference types and null-handling operators | all | yes |
| collections-choice | Choosing between List, Dictionary, HashSet, Queue, and friends | all | yes |
| linq-basics | LINQ query and method syntax | junior, mid | yes |
| deferred-execution | LINQ deferred execution and multiple enumeration | mid, senior | yes |
| oop-pillars | OOP: encapsulation, inheritance, polymorphism, abstraction | junior, mid | yes |
| interfaces-vs-abstract | Interfaces vs abstract classes (incl. default interface methods) | all | yes |
| generics-constraints | Generics and constraints | mid, senior | yes |
| variance | Covariance and contravariance | senior | yes |
| delegates-events | Delegates, events, and Func/Action | junior, mid | yes |
| lambdas-closures | Lambdas and captured variables | mid, senior | yes |
| exceptions-handling | Exception handling: try/catch/finally, filters, rethrow | all | yes |
| idisposable-using | IDisposable, using, and the dispose pattern | all | yes |
| records-and-equality | Records, value equality, and with-expressions | mid, senior | yes |
| pattern-matching | Pattern matching and switch expressions | junior, mid | yes |
| async-await | async/await and the Task model | mid, senior | yes |
| async-pitfalls | async pitfalls: async void, deadlocks, fire-and-forget | mid, senior | yes |
| configureawait | ConfigureAwait and synchronization contexts | senior | no |
| cancellation | CancellationToken and cooperative cancellation | mid, senior | yes |
| threads-and-tasks | Task vs Thread vs ThreadPool vs Parallel | mid, senior | no |
| thread-safety | Thread safety, locks, and Interlocked | mid, senior | no |
| concurrent-collections | Concurrent collections and Channel<T> | senior | yes |
| iterators-yield | Iterators and yield return | mid | yes |
| span-memory | Span<T>, Memory<T>, and allocation-free code | senior | yes |
| struct-ref-features | ref struct, readonly struct, in/ref/out parameters | senior | yes |
| gc-generations | Garbage collection and generations | mid, senior | no |
| finalizers-weak-refs | Finalizers, WeakReference, and GC.SuppressFinalize | senior | no |
| event-leaks | Memory leaks via event handlers and static references | mid, senior | no |
| performance-profiling | Finding and fixing performance problems | senior | no |
| reflection-attributes | Reflection and custom attributes | mid, senior | yes |
| source-generators | Source generators and compile-time code | senior | no |
| di-lifetimes | Dependency injection and service lifetimes | mid, senior | yes |
| solid-principles | SOLID principles in C# | junior, mid | yes |
| ef-core-basics | EF Core: tracking, N+1, and IQueryable vs IEnumerable | mid, senior | no |
| immutability-patterns | Immutability: init, required, readonly, and frozen collections | mid, senior | yes |
| extension-methods | Extension methods and extension members | junior, mid | yes |
| static-and-sealed | static, sealed, and access modifiers | junior | yes |
| equality-hashcode | Equals, GetHashCode, and IEquatable<T> | mid, senior | yes |
| unit-testing | Unit testing, mocking, and testability | all | no |
| recent-csharp | Recent C# features (latest two versions) | mid, senior | yes |
| csharp-basics | Core syntax: loops, switch, ternary, var, and tuples | junior | yes |
| string-formatting | String interpolation, formatting, and culture | junior | yes |
| classes-objects | Classes, objects, constructors, fields, and properties | junior | yes |
| dotnet-platform | .NET basics: CLR, JIT, managed code, assemblies, and NuGet | junior, mid | no |
| overload-resolution | Method overloading, optional parameters, and named arguments | junior, mid | yes |

## Angles

| id | angle | levels | mc | code | judgment | needs_runnable |
|----|-------|--------|----|------|----------|----------------|
| explain | Explain it in your own words | all | yes | no | no | no |
| compare | Compare it with a related concept | all | yes | no | no | no |
| use-case | When and why would you use it? | all | yes | no | no | no |
| predict-output | What does this code print? | all | yes | yes | no | yes |
| spot-bug | Spot the bug | all | yes | yes | no | no |
| write-code | Write a small piece of code | all | no | yes | no | no |
| when-not | When would you NOT use it? | mid, senior | yes | no | yes | no |
| scenario | Real-world scenario | mid, senior | yes | no | yes | no |
| design | Design / trade-off discussion | senior | no | no | yes | no |
