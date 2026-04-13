# Spring → Quarkus Migration: Root Context
# Version: 1.0 | Reference: quarkusio/spring-quarkus-perf-comparison

---

## What This File Is
This is the ONLY background context every migration agent needs.
It is intentionally short. Agents must not read outside this file unless a phase prompt says so.

---

## The 3-Phase Contract (Never Break This)

| Agent | Reads | Writes | Touches Code? |
|-------|-------|--------|---------------|
| Research Agent | Source files (budget: 15 files max) | research-[module].md | NO |
| Planning Agent | research-[module].md only | plan-[module].md | NO |
| Implement Agent | plan-[module].md + progress-[module].md | migrated source code | YES |

---

## Context Budget Rules (The 40% Rule)

- Research Agent: Stop reading at 30% context. Write what you have, list unread files.
- Planning Agent: Stop planning at 30% context. Split into plan-part1, plan-part2.
- Implement Agent: Check context every 3 files. Above 35% → write progress.md, stop session.
- NEVER continue past 40% context. The output degrades. Start fresh.

---

## STOP Signs — Human Decision Required (Never Auto-Convert)

These patterns require a human decision before any agent proceeds:

1. `@Scope("prototype")` — CDI @Dependent is NOT equivalent. Human must decide.
2. `@Query("...")` on a repository method — JPQL may not translate directly.
3. Any Spring Security class (`WebSecurityConfigurerAdapter`, `SecurityFilterChain`, etc.)
4. `@Async` methods — Quarkus reactive/virtual thread model is different.
5. `@Cacheable` / Spring Cache — Quarkus uses different cache extension.
6. Spring Batch — No direct Quarkus equivalent. Requires redesign.
7. Spring Integration / Spring Events — needs manual mapping.
8. Lazy-loaded JPA `@OneToMany` / `@ManyToOne` without explicit `FetchType.EAGER`
   (OSIV is ON by default in Spring, OFF in Quarkus — silent runtime crash risk).

When you hit a STOP sign: write it to `risks-[module].md` and move on. Do NOT guess.

---

## Safe Mechanical Conversions (Agents May Auto-Apply)

### DI & Lifecycle
| Spring | Quarkus | Notes |
|--------|---------|-------|
| `@Autowired` | `@Inject` | jakarta.inject.Inject |
| `@Service` | `@ApplicationScoped` | |
| `@Component` | `@ApplicationScoped` | |
| `@Repository` (class) | `@ApplicationScoped` | |
| `@Configuration` | Remove — use `@Produces` or `application.yml` | |
| `@Bean` method | `@Produces` method | |
| `@Value("${x}")` | `@ConfigProperty(name="x")` | |
| `@SpringBootApplication` | **DELETE THE FILE** | Quarkus needs no main |

### REST Layer
| Spring | Quarkus | Notes |
|--------|---------|-------|
| `@RestController` | Remove (class-level `@Path` covers it) | |
| `@RequestMapping("/path")` | `@Path("/path")` on class | |
| `@GetMapping("/{id}")` | `@GET` + `@Path("/{id}")` | |
| `@PostMapping` | `@POST` | |
| `@PutMapping("/{id}")` | `@PUT` + `@Path("/{id}")` | |
| `@DeleteMapping("/{id}")` | `@DELETE` + `@Path("/{id}")` | |
| `@PathVariable Long id` | `@PathParam("id") Long id` | |
| `@RequestParam String x` | `@QueryParam("x") String x` | |
| `@RequestBody` | Remove (JAX-RS infers body param) | |
| `ResponseEntity<T>` | `T` or `Response` | |
| Add to class: | `@Produces(MediaType.APPLICATION_JSON)` | |
| Add to class: | `@Consumes(MediaType.APPLICATION_JSON)` | |
| Rename `*Controller` | `*Resource` | |

### Persistence Layer
| Spring | Quarkus | Notes |
|--------|---------|-------|
| `extends JpaRepository<T, ID>` | `implements PanacheRepository<T>` | Use Repository pattern |
| Add to class: | `@ApplicationScoped` | |
| `save(entity)` | `persist(entity)` | **persist() returns void** — do NOT assign its return value. After persist, return the entity you passed in: `repo.persist(entity); return entity;` |
| `findById(id)` | `findByIdOptional(id)` → returns `Optional<T>` | |
| `findAll()` | `listAll()` | |
| `deleteById(id)` | `deleteById(id)` | Same |
| `existsById(id)` | `findByIdOptional(id).isPresent()` | |
| `findBy<Field>(val)` | `list("<field>", val)` | |
| `count()` | `count()` | Same |
| `@Transactional` | `@Transactional` | jakarta.transaction.Transactional — **Jakarta @Transactional has NO `propagation` or `readOnly` attributes**. Map as: `propagation=SUPPORTS` → `@Transactional(Transactional.TxType.SUPPORTS)`, `propagation=REQUIRES_NEW` → `@Transactional(Transactional.TxType.REQUIRES_NEW)`. Drop `readOnly=true` entirely (add a TODO comment). Remove `import static org.springframework.transaction.annotation.Propagation.*` and the Spring Transactional import. |

### Configuration (application.yml)
| Spring Key | Quarkus Key |
|------------|-------------|
| `spring.datasource.url` | `quarkus.datasource.jdbc.url` |
| `spring.datasource.username` | `quarkus.datasource.username` |
| `spring.datasource.password` | `quarkus.datasource.password` |
| `spring.datasource.driver-class-name` | `quarkus.datasource.db-kind` (use: postgresql/mysql/h2) |
| `spring.jpa.hibernate.ddl-auto` | `quarkus.hibernate-orm.database.generation` |
| `spring.jpa.show-sql` | `quarkus.hibernate-orm.log.sql` |
| `server.port` | `quarkus.http.port` |
| `logging.level.root` | `quarkus.log.level` |
| `spring.jpa.open-in-view` | Remove (Quarkus has no OSIV — fix lazy loading instead) |

### pom.xml Dependencies
| Spring Starter | Quarkus Extension |
|----------------|-------------------|
| `spring-boot-starter-web` | `quarkus-resteasy-reactive-jackson` |
| `spring-boot-starter-data-jpa` | `quarkus-hibernate-orm-panache` |
| `spring-boot-starter-validation` | `quarkus-hibernate-validator` |
| `spring-boot-starter-actuator` | `quarkus-smallrye-health` |
| `spring-boot-starter-test` | `quarkus-junit5` + `rest-assured` |
| `spring-boot-starter-aop` | `quarkus-arc` |
| `spring-boot-starter-cache` | `quarkus-cache` |
| `spring-boot-starter-mail` | `quarkus-mailer` |
| `spring-boot-starter-amqp` | `quarkus-messaging-rabbitmq` |
| `spring-boot-starter-kafka` | `quarkus-messaging-kafka` |
| `spring-boot-maven-plugin` | `quarkus-maven-plugin` |

### Test Layer
| Spring | Quarkus |
|--------|---------|
| `@SpringBootTest` | `@QuarkusTest` |
| `@AutoConfigureMockMvc` | Remove (use RestAssured) |
| `MockMvc` inject + calls | `RestAssured.given().when().then()` |
| `@MockBean` | `@InjectMock` (quarkus-junit5-mockito) |
| `@DataJpaTest` | `@QuarkusTest` + `@TestTransaction` |

---

## Reference Implementation
The quarkusio/spring-quarkus-perf-comparison repo is ground truth.
- springboot3/ = canonical Spring source pattern
- quarkus3/ = canonical Quarkus target pattern
- quarkus3-spring-compatibility/ = intermediate step using Spring annotations on Quarkus runtime

---

## Migration Order Within a Module
1. `pom.xml` — always first (sets up the build)
2. Delete `@SpringBootApplication` class
3. `application.yml` / `application.properties`
4. Entity classes (add Panache if Active Record, or leave as JPA entities)
5. Repository interfaces → PanacheRepository implementations
6. Service classes (DI annotations only, logic untouched)
7. Controller → Resource classes (REST layer)
8. Tests — last, after compile succeeds
