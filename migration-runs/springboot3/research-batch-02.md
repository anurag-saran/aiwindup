## Batch 2 Findings

### Controllers Found
none (no controllers in this batch)

### Services Found
| Class | Annotations | Injected Deps | Key Operations |
|-------|-------------|---------------|----------------|
| `FruitService` | `@Service`, `@Transactional`, `@WithSpan` | `FruitRepository` (constructor injection) | `getAllFruits()`, `getFruitByName(String)`, `createFruit(FruitDTO)` |

### Repositories Found
none (no repository definitions in this batch; `FruitRepository` is referenced but was in batch 1)

### Entities Found
none (no entity definitions in this batch)

### Config Found (application.yml/properties)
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
| `server.tomcat.max-keep-alive-requests` | `-1` | Not applicable (Quarkus uses Vert.x/Undertow, not Tomcat) |
| `spring.jpa.hibernate.ddl-auto` (test) | `create-drop` | `quarkus.hibernate-orm.database.generation=drop-and-create` (test profile) |
| `spring.sql.init.mode` (test) | `always` | `quarkus.hibernate-orm.sql-load-script=import.sql` (test profile) |

### SQL Init Files Found
none (no data.sql/schema.sql files in this batch, but `spring.sql.init.mode=always` and `defer-datasource-initialization=true` suggest they exist — check batch 1 findings)

### pom.xml Dependencies Found
none (no pom.xml in this batch)

### Test Files Found
| File (relative path) | Type | Spring Test Deps Used | Action Needed |
|----------------------|------|-----------------------|---------------|
| `src/test/java/org/acme/ContainersConfig.java` | Test configuration | `@TestConfiguration`, `@ServiceConnection`, `@Bean`, Testcontainers `PostgreSQLContainer` | Replace with Quarkus DevServices (auto-provisions PostgreSQL). Delete this file. |
| `src/test/java/org/acme/SpringBoot3ApplicationTests.java` | Context smoke test | `@SpringBootTest`, `@Import` | Replace with `@QuarkusTest`. Remove `@Import`. DevServices replaces Testcontainers config. |
| `src/test/java/org/acme/TestApplication.java` | Test main class | `SpringApplication.from().with().run()` | **DELETE** — Quarkus has no test main class. |
| `src/test/java/org/acme/repository/FruitRepositoryTests.java` | Repository integration test | `@SpringBootTest`, `@Autowired`, `@Import`, `jakarta.transaction.Transactional` | Replace with `@QuarkusTest`, `@Inject`. Remove `@Import`. DevServices replaces Testcontainers. |
| `src/test/java/org/acme/rest/FruitControllerTests.java` | Controller test with mocking | `@SpringBootTest`, `@AutoConfigureMockMvc`, `MockMvc`, `@MockitoBean`, `@Import` | Replace with `@QuarkusTest` + RestAssured. Replace `@MockitoBean` with `@InjectMock` (quarkus-junit5-mockito). Rewrite HTTP assertions to RestAssured. |
| `src/test/resources/application.yml` | Test config | Spring datasource/JPA/jackson config | Convert to `src/test/resources/application.properties` with `%test` profile or Quarkus test config. DevServices eliminates datasource config. |

### ⛔ STOP Signs Found
- **[@Cacheable / L2 Cache]** in `application.yml`: Hibernate L2 cache is enabled (`use_second_level_cache: true`) with JCache region factory. → Quarkus uses `quarkus-hibernate-cache` (backed by Caffeine) with different configuration. Requires human decision on cache strategy and which entities are cached.
- **[@Transactional(propagation = SUPPORTS, readOnly = true)]** in `FruitService.java`: Uses Spring `@Transactional` with `propagation = SUPPORTS` and `readOnly = true`. Quarkus `@Transactional` (jakarta) does not support `readOnly` or `SUPPORTS` propagation directly. → Human must decide whether to drop `readOnly`/`SUPPORTS` or use alternative approach.

### ✅ Safe Auto-Conversions
| File | Spring Pattern | Quarkus Target | Confidence |
|------|---------------|----------------|------------|
| `FruitService.java` | `@Service` | `@ApplicationScoped` | HIGH |
| `FruitService.java` | Constructor injection (implicit `@Autowired`) | `@Inject` (or keep constructor injection — CDI supports it) | HIGH |
| `FruitService.java` | `@Transactional` (no-arg, on `createFruit`) | `@jakarta.transaction.Transactional` | HIGH |
| `FruitService.java` | `@WithSpan` / `@SpanAttribute` (OpenTelemetry) | Keep as-is — Quarkus supports `opentelemetry-instrumentation-annotations` | HIGH |
| `application.yml` | `spring.datasource.*` | `quarkus.datasource.*` | HIGH |
| `application.yml` | `spring.datasource.hikari.maximum-pool-size=50` | `quarkus.datasource.jdbc.max-size=50` | HIGH |
| `application.yml` | `spring.jackson.default-property-inclusion=non_empty` | `quarkus.jackson.serialization-inclusion=non-empty` | HIGH |
| `application.yml` | `otel.traces.sampler` / `sampler.arg` | `quarkus.otel.traces.sampler` / `quarkus.otel.traces.sampler.arg` | HIGH |
| `application.yml` | `management.endpoints` (health + prometheus) | Add `quarkus-smallrye-health` + `quarkus-micrometer-registry-prometheus` extensions | HIGH |
| `TestApplication.java` | Spring Boot test main class | DELETE — no Quarkus equivalent needed | HIGH |