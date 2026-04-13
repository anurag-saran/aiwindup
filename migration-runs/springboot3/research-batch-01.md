## Batch 1 Findings

### Controllers Found
| Class | Base Path | Method | HTTP | Path | Returns | Params |
|-------|-----------|--------|------|------|---------|--------|
| FruitController | /fruits | getAll | GET | / | List\<FruitDTO\> | — |
| FruitController | /fruits | getFruit | GET | /{name} | ResponseEntity\<FruitDTO\> | @PathVariable String name |
| FruitController | /fruits | addFruit | POST | / | FruitDTO | @Valid @RequestBody FruitDTO fruit |

### Services Found
| Class | Annotations | Injected Deps | Key Operations |
|-------|-------------|---------------|----------------|
| FruitService | (not in this batch — referenced but file not provided) | — | getAllFruits, getFruitByName, createFruit |

### Repositories Found
| Interface/Class | Entity | Extends | Custom Methods | Has @Query | Lazy Associations |
|----------------|--------|---------|----------------|------------|------------------|
| FruitRepository | Fruit | JpaRepository\<Fruit, Long\> | findByName(String), findAll() (override) | No | N/A (interface) |

### Entities Found
| Class | Table | Key | Lazy Fields | Cached? | Special |
|-------|-------|-----|-------------|---------|---------|
| Fruit | fruits | Long id (sequence: fruits_seq) | storePrices: @OneToMany(mappedBy="fruit") — **no FetchType specified (defaults LAZY)** | No | @NaturalId on name |
| Store | stores | Long id (sequence: stores_seq) | None | Yes (@Cacheable) | @NaturalId on name; @Embedded Address |
| StoreFruitPrice | store_fruit_prices | @EmbeddedId StoreFruitPriceId | fruit: @ManyToOne(fetch=LAZY) | No (but store association has @Cache) | @MapsId on both store and fruit; store is EAGER with @Cache(NONSTRICT_READ_WRITE) |
| StoreFruitPriceId | (embedded) | Composite (storeId, fruitId) | — | — | record, implements Serializable |
| Address | (embedded) | — | — | — | record @Embeddable |

### Config Found (application.yml/properties)
| Spring Key | Value | Quarkus Equivalent |
|------------|-------|--------------------|
| (application.properties/yml not included in this batch) | — | — |

### SQL Init Files Found
| File | Spring Convention | Quarkus Action |
|------|-------------------|----------------|
| none | — | — |

### pom.xml Dependencies Found
| Artifact | Version | Quarkus Equivalent |
|----------|---------|-------------------|
| spring-boot-starter-parent | 3.5.13 | io.quarkus.platform:quarkus-bom |
| spring-boot-starter-data-jpa | (managed) | quarkus-hibernate-orm-panache or quarkus-spring-data-jpa |
| spring-boot-starter-web | (managed) | quarkus-resteasy-reactive-jackson (or quarkus-rest) |
| spring-boot-starter-validation | (managed) | quarkus-hibernate-validator |
| spring-boot-starter-actuator | (managed) | quarkus-smallrye-health + quarkus-micrometer |
| micrometer-registry-prometheus | (managed) | quarkus-micrometer-registry-prometheus |
| micrometer-java21 | (managed) | May not be needed; check Quarkus VT support |
| postgresql | (managed) | quarkus-jdbc-postgresql |
| hibernate-jcache | (managed) | quarkus-hibernate-orm (built-in L2 cache support) + quarkus-cache |
| caffeine | (managed) | Included via quarkus-cache (uses Caffeine internally) |
| caffeine:jcache | (managed) | May not be needed; Quarkus configures L2 cache differently |
| opentelemetry-spring-boot-starter | 2.25.0 | quarkus-opentelemetry |
| spring-boot-starter-test | (managed) | quarkus-junit5 + rest-assured |
| spring-boot-testcontainers | (managed) | quarkus-test-containers or Quarkus Dev Services |
| testcontainers:postgresql | (managed) | Quarkus Dev Services for PostgreSQL (auto) |
| hibernate-enhance-maven-plugin | (managed) | Not needed; Quarkus enhances at build time |
| native-maven-plugin (GraalVM) | (managed) | quarkus-maven-plugin handles native builds |
| spring-boot-maven-plugin | (managed) | quarkus-maven-plugin |

### Test Files Found
| File (relative path) | Type | Spring Test Deps Used | Action Needed |
|----------------------|------|-----------------------|---------------|
| none in this batch | — | — | — |

### ⛔ STOP Signs Found
- **[Lazy JPA @OneToMany]** in `Fruit.java`: `@OneToMany(mappedBy = "fruit") private List<StoreFruitPrice> storePrices` — no explicit FetchType, defaults to LAZY. Spring OSIV is ON by default, Quarkus has no OSIV. Accessing `storePrices` outside a transaction will cause `LazyInitializationException` in Quarkus. Human must decide fetch strategy.
- **[Lazy JPA @ManyToOne]** in `StoreFruitPrice.java`: `@ManyToOne(fetch = FetchType.LAZY) ... private Fruit fruit` — explicit LAZY on `@ManyToOne`. Same OSIV concern; human must decide.
- **[Spring Cache / L2 Cache Configuration]** in `L2CacheConfiguration.java`: Complex programmatic JCache/Caffeine L2 cache setup with `HibernatePropertiesCustomizer` and `@Bean CacheManager`. Quarkus configures Hibernate L2 cache entirely differently (via `application.properties`). Requires human redesign.
- **[@Transactional propagation=SUPPORTS]** in `FruitRepository.java`: `@Transactional(propagation = SUPPORTS, readOnly = true)` — Quarkus `@Transactional` (jakarta) does not support `propagation` or `readOnly` attributes directly. Human must decide approach.

### ✅ Safe Auto-Conversions
| File | Spring Pattern | Quarkus Target | Confidence |
|------|---------------|----------------|------------|
| SpringBoot3Application.java | @SpringBootApplication main class | DELETE file entirely | HIGH |
| GraalVMConfig.java | @Configuration + @ImportRuntimeHints (GraalVM native hints) | DELETE file — Quarkus handles native image registration automatically | HIGH |
| L2CacheRuntimeHints.java | RuntimeHintsRegistrar for GraalVM | DELETE file — Quarkus handles native image reflection registration | HIGH |
| FruitController.java | @RestController | Remove, add @Path("/fruits") on class | HIGH |
| FruitController.java | @RequestMapping("/fruits") | @Path("/fruits") | HIGH |
| FruitController.java | @GetMapping | @GET + @Path where needed | HIGH |
| FruitController.java | @PostMapping | @POST | HIGH |
| FruitController.java | @PathVariable | @PathParam("name") | HIGH |
| FruitController.java | Constructor injection (implicit @Autowired) | @Inject | HIGH |
| FruitController.java | ResponseEntity\<T\> | jakarta.ws.rs.core.Response or RestResponse\<T\> | HIGH |
| FruitRepository.java | @Repository on interface extending JpaRepository | Use quarkus-spring-data-jpa extension (compatible) or convert to PanacheRepository | HIGH |
| AddressMapper.java | Plain utility class | No change needed | HIGH |
| FruitMapper.java | Plain utility class | No change needed | HIGH |
| StoreMapper.java | Plain utility class | No change needed | HIGH |
| StoreFruitPriceMapper.java | Plain utility class | No change needed | HIGH |
| Address.java | JPA @Embeddable record | No change needed | HIGH |
| StoreFruitPriceId.java | JPA @Embeddable record | No change needed | HIGH |
| All DTO records | Plain records with validation | No change needed | HIGH |