# Spring → Quarkus Migration Research: springboot3
**Date:** 2026-04-13
**Files analyzed:** 28
**Batches processed:** 2

---

## 1. Entry Points (REST Controllers)

| Class | Base Path | Method | HTTP | Path | Returns | Params |
|-------|-----------|--------|------|------|---------|--------|
| FruitController | /fruits | getAll | GET | / | List\<FruitDTO\> | — |
| FruitController | /fruits | getFruit | GET | /{name} | ResponseEntity\<FruitDTO\> | @PathVariable String name |
| FruitController | /fruits | addFruit | POST | / | FruitDTO | @Valid @RequestBody FruitDTO fruit |

## 2. Service Layer

| Class | Annotations | Injected Deps | Key Operations |
|-------|-------------|---------------|----------------|
| FruitService | @Service, @Transactional, @WithSpan | FruitRepository (constructor injection) | getAllFruits(), getFruitByName(String), createFruit(FruitDTO) |

## 3. Persistence Layer

### Repositories

| Interface/Class | Entity | Extends | Custom Methods | Has @Query | Lazy Associations |
|----------------|--------|---------|----------------|------------|------------------|
| FruitRepository | Fruit | JpaRepository\<Fruit, Long\> | findByName(String), findAll() (override) | No | N/A (interface) |

### Entities

| Class | Table | Key | Lazy Fields | Cached? | Special |
|-------|-------|-----|-------------|---------|---------|
| Fruit | fruits | Long id (sequence: fruits_seq) | storePrices: @OneToMany(mappedBy="fruit") — **no FetchType specified (defaults LAZY)** | No | @NaturalId on name |
| Store | stores | Long id (sequence: stores_seq) | None | Yes (@Cacheable) | @NaturalId on name; @Embedded Address |
| StoreFruitPrice | store_fruit_prices | @EmbeddedId StoreFruitPriceId | fruit: @ManyToOne(fetch=LAZY) | No (but store association has @Cache) | @MapsId on both store and fruit; store is EAGER with @Cache(NONSTRICT_READ_WRITE) |
| StoreFruitPriceId | (embedded) | Composite (storeId, fruitId) | — | — | record, implements Serializable |
| Address | (embedded) | — | — | — | record @Embeddable |

### Association Map
- **Fruit** → (1:N) **StoreFruitPrice** via `storePrices` (mappedBy="fruit", default LAZY)
- **StoreFruitPrice** → (N:1) **Fruit** via `fruit` (explicit LAZY)
- **StoreFruitPrice** → (N:1) **Store** via `store` (EAGER, with @Cache NONSTRICT_READ_WRITE)
- **Store** → embeds **Address**

## 4. Configuration (Non-Default Values Only)

| Spring Key | Value | Quarkus Equivalent |
|------------|-------|--------------------|
| `spring.application.name` | `springboot3` | `quarkus.application.name=springboot3` |
| `spring.datasource.username` | `fruits` | `quarkus.datasource.username=fruits` |
| `spring.datasource.password` | `fruits` | `quarkus.datasource.password=fruits` |
| `spring.datasource.url` | `jdbc:postgresql://localhost:5432/fruits` | `quarkus.datasource.jdbc.url=jdbc:postgresql://localhost:5432/fruits` |
| `spring.datasource.hikari.maximum-pool-size` | `50` | `quarkus.datasource.jdbc.max-size=50` |
| `spring.jackson.default-property-inclusion` | `non_empty` | `quarkus.jackson.serialization-inclusion=non-empty` |
| `spring.jpa.open-in-view` | `false` | No action (Quarkus has no OSIV — already aligned) |
| `spring.jpa.defer-datasource-initialization` | `true` | `quarkus.hibernate-orm.sql-load-script=import.sql` |
| `spring.jpa.properties.hibernate.cache.use_second_level_cache` | `true` | `quarkus.hibernate-orm.cache."<entity>".expiration.max-idle` + `quarkus-hibernate-cache` extension |
| `spring.jpa.properties.hibernate.cache.region.factory_class` | `jcache` | Quarkus manages cache region factory automatically with `quarkus-hibernate-cache` |
| `spring.jpa.properties.hibernate.default_batch_fetch_size` | `16` | `quarkus.hibernate-orm.fetch.batch-size=16` |
| `otel.traces.sampler` | `traceidratio` | `quarkus.otel.traces.sampler=traceidratio` |
| `otel.traces.sampler.arg` | `0.1` | `quarkus.otel.traces.sampler.arg=0.1` |
| `management.endpoints.web.exposure.include` | `health, prometheus` | `quarkus-smallrye-health` + `quarkus-micrometer-registry-prometheus` extensions |
| `server.tomcat.max-keep-alive-requests` | `-1` | Not applicable (Quarkus uses Vert.x, not Tomcat) |
| `spring.jpa.hibernate.ddl-auto` (test) | `create-drop` | `%test.quarkus.hibernate-orm.database.generation=drop-and-create` |
| `spring.sql.init.mode` (test) | `always` | `%test.quarkus.hibernate-orm.sql-load-script=import.sql` |

## 5. pom.xml Dependencies

| Artifact | Version | Quarkus Equivalent |
|----------|---------|-------------------|
| spring-boot-starter-parent | 3.5.13 | io.quarkus.platform:quarkus-bom |
| spring-boot-starter-data-jpa | (managed) | quarkus-hibernate-orm-panache or quarkus-spring-data-jpa |
| spring-boot-starter-web | (managed) | quarkus-resteasy-reactive-jackson (or quarkus-rest) |
| spring-boot-starter-validation | (managed) | quarkus-hibernate-validator |
| spring-boot-starter-actuator | (managed) | quarkus-smallrye-health + quarkus-micrometer |
| micrometer-registry-prometheus | (managed) | quarkus-micrometer-registry-prometheus |
| micrometer-java21 | (managed) | May not be needed; check Quarkus virtual thread support |
| postgresql | (managed) | quarkus-jdbc-postgresql |
| hibernate-jcache | (managed) | quarkus-hibernate-orm (built-in L2 cache support) + quarkus-cache |
| caffeine | (managed) | Included via quarkus-cache (uses Caffeine internally) |
| caffeine:jcache | (managed) | May not be needed; Quarkus configures L2 cache differently |
| opentelemetry-spring-boot-starter | 2.25.0 | quarkus-opentelemetry |
| spring-boot-starter-test | (managed) | quarkus-junit5 + rest-assured |
| spring-boot-testcontainers | (managed) | Quarkus Dev Services (auto-provisions containers) |
| testcontainers:postgresql | (managed) | Quarkus Dev Services for PostgreSQL (auto) |
| hibernate-enhance-maven-plugin | (managed) | Not needed; Quarkus enhances at build time |
| native-maven-plugin (GraalVM) | (managed) | quarkus-maven-plugin handles native builds |
| spring-boot-maven-plugin | (managed) | quarkus-maven-plugin |

## 5a. SQL Init Files

| File | Spring Convention | Quarkus Action |
|------|-------------------|----------------|
| data.sql (implied by `spring.jpa.defer-datasource-initialization=true` and `spring.sql.init.mode=always`) | Spring auto-executes data.sql after Hibernate init | Rename to `import.sql` in `src/main/resources/`; set `quarkus.hibernate-orm.sql-load-script=import.sql` |

## 5b. Test Files

| File (relative path) | Type | Spring Test Deps Used | Action Needed |
|----------------------|------|-----------------------|---------------|
| `src/test/java/org/acme/ContainersConfig.java` | Test configuration | `@TestConfiguration`, `@ServiceConnection`, `@Bean`, Testcontainers `PostgreSQLContainer` | Replace with Quarkus DevServices (auto-provisions PostgreSQL). **DELETE** this file. |
| `src/test/java/org/acme/SpringBoot3ApplicationTests.java` | Context smoke test | `@SpringBootTest`, `@Import` | Replace with `@QuarkusTest`. Remove `@Import`. DevServices replaces Testcontainers config. |
| `src/test/java/org/acme/TestApplication.java` | Test main class | `SpringApplication.from().with().run()` | **DELETE** — Quarkus has no test main class. |
| `src/test/java/org/acme/repository/FruitRepositoryTests.java` | Repository integration test | `@SpringBootTest`, `@Autowired`, `@Import`, `jakarta.transaction.Transactional` | Replace with `@QuarkusTest`, `@Inject`. Remove `@Import`. DevServices replaces Testcontainers. |
| `src/test/java/org/acme/rest/FruitControllerTests.java` | Controller test with mocking | `@SpringBootTest`, `@AutoConfigureMockMvc`, `MockMvc`, `@MockitoBean`, `@Import` | Replace with `@QuarkusTest` + RestAssured. Replace `@MockitoBean` with `@InjectMock` (quarkus-junit5-mockito). Rewrite HTTP assertions to RestAssured. |
| `src/test/resources/application.yml` | Test config | Spring datasource/JPA/jackson config | Convert to `src/test/resources/application.properties` with `%test` profile. DevServices eliminates datasource config. |

## 6. ⛔ STOP Signs — Human Decision Required

### Lazy Loading / OSIV
- [ ] **Lazy @OneToMany in `Fruit.java`**: `@OneToMany(mappedBy = "fruit") private List<StoreFruitPrice> storePrices` — no explicit FetchType, defaults to LAZY. Spring OSIV is OFF (`spring.jpa.open-in-view=false`), but Spring may still rely on open transactions at the controller level. Quarkus has no OSIV. Accessing `storePrices` outside a transaction will cause `LazyInitializationException`. Human must decide fetch strategy (JOIN FETCH, EntityGraph, DTO projection, or EAGER).
- [ ] **Lazy @ManyToOne in `StoreFruitPrice.java`**: `@ManyToOne(fetch = FetchType.LAZY) private Fruit fruit` — explicit LAZY. Same concern as above; human must decide whether this lazy association is accessed outside transactional boundaries.

### Transaction Propagation / ReadOnly
- [ ] **@Transactional(propagation = SUPPORTS, readOnly = true) in `FruitRepository.java`**: Spring's `@Transactional` with `propagation = SUPPORTS` and `readOnly = true`. Quarkus `@jakarta.transaction.Transactional` does not support `propagation` or `readOnly` attributes directly. Human must decide: drop these attributes, use `@Transactional(TxType.SUPPORTS)` for propagation, or adopt a different pattern.
- [ ] **@Transactional(propagation = SUPPORTS, readOnly = true) in `FruitService.java`**: Same Spring `@Transactional` pattern on service methods. Human must decide approach for read-only transaction semantics in Quarkus.

### L2 Cache Configuration
- [ ] **Programmatic L2 Cache Setup in `L2CacheConfiguration.java`**: Complex `@Configuration` class with `HibernatePropertiesCustomizer`, `@Bean CacheManager` using JCache/Caffeine. Quarkus configures Hibernate L2 cache entirely differently via `application.properties` and the `quarkus-hibernate-cache` extension. Requires human redesign of cache topology (which entities/collections are cached, TTL, eviction policies).
- [ ] **Hibernate L2 Cache enabled in `application.yml`**: `use_second_level_cache: true` with `region.factory_class: jcache`. Quarkus uses its own cache region factory. Human must map cached entities (`Store` with `@Cacheable`, `StoreFruitPrice.store` with `@Cache(NONSTRICT_READ_WRITE)`) to Quarkus `application.properties` cache configuration.

## 7. ✅ Safe Auto-Convert List

| File | Spring Pattern | Quarkus Target | Confidence |
|------|---------------|----------------|------------|
| `SpringBoot3Application.java` | @SpringBootApplication main class | **DELETE** file entirely | HIGH |
| `GraalVMConfig.java` | @Configuration + @ImportRuntimeHints (GraalVM native hints) | **DELETE** file — Quarkus handles native image registration automatically | HIGH |
| `L2CacheRuntimeHints.java` | RuntimeHintsRegistrar for GraalVM | **DELETE** file — Quarkus handles native image reflection registration | HIGH |
| `TestApplication.java` | Spring Boot test main class | **DELETE** — no Quarkus equivalent needed | HIGH |
| `FruitController.java` | @RestController + @RequestMapping("/fruits") | @Path("/fruits") on class, remove @RestController | HIGH |
| `FruitController.java` | @GetMapping | @GET + @Path where needed | HIGH |
| `FruitController.java` | @PostMapping | @POST | HIGH |
| `FruitController.java` | @PathVariable | @PathParam("name") | HIGH |
| `FruitController.java` | @RequestBody | Remove (implicit in RESTEasy) or keep explicitly | HIGH |
| `FruitController.java` | Constructor injection (implicit @Autowired) | @Inject | HIGH |
| `FruitController.java` | ResponseEntity\<T\> | jakarta.ws.rs.core.Response or RestResponse\<T\> | HIGH |
| `FruitService.java` | @Service | @ApplicationScoped | HIGH |
| `FruitService.java` | Constructor injection (implicit @Autowired) | @Inject (or keep constructor injection — CDI supports it) | HIGH |
| `FruitService.java` | @Transactional (no-arg, on createFruit) | @jakarta.transaction.Transactional | HIGH |
| `FruitService.java` | @WithSpan / @SpanAttribute (OpenTelemetry) | Keep as-is — Quarkus supports opentelemetry-instrumentation-annotations | HIGH |
| `FruitRepository.java` | @Repository extending JpaRepository | Use quarkus-spring-data-jpa extension (compatible) or convert to PanacheRepository | HIGH |
| `AddressMapper.java` | Plain utility class | No change needed | HIGH |
| `FruitMapper.java` | Plain utility class | No change needed | HIGH |
| `StoreMapper.java` | Plain utility class | No change needed | HIGH |
| `StoreFruitPriceMapper.java` | Plain utility class | No change needed | HIGH |
| `Address.java` | JPA @Embeddable record | No change needed | HIGH |
| `StoreFruitPriceId.java` | JPA @Embeddable record | No change needed | HIGH |
| All DTO records | Plain records with validation annotations | No change needed | HIGH |
| `application.yml` | `spring.datasource.*` | `quarkus.datasource.*` | HIGH |
| `application.yml` | `spring.datasource.hikari.maximum-pool-size=50` | `quarkus.datasource.jdbc.max-size=50` | HIGH |
| `application.yml` | `spring.jackson.default-property-inclusion=non_empty` | `quarkus.jackson.serialization-inclusion=non-empty` | HIGH |
| `application.yml` | `otel.traces.sampler` / `sampler.arg` | `quarkus.otel.traces.sampler` / `quarkus.otel.traces.sampler.arg` | HIGH |
| `application.yml` | `management.endpoints` (health + prometheus) | Add `quarkus-smallrye-health` + `quarkus-micrometer-registry-prometheus` extensions | HIGH |
| `ContainersConfig.java` | @TestConfiguration + Testcontainers | **DELETE** — Quarkus DevServices auto-provisions PostgreSQL | HIGH |

## 8. Summary Statistics
- Controllers: 1
- Services: 1
- Repositories: 1
- Entities: 5 (Fruit, Store, StoreFruitPrice, StoreFruitPriceId, Address)
- STOP Signs: 6
- Safe Auto-Conversions: 29

---
*Generated by research_agent.py — Review Section 6 before starting Phase 2*