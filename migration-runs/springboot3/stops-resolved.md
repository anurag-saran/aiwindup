# STOP Signs: Auto-Resolved

**5 STOP signs resolved automatically**
**15 fix steps generated**

These have been added to `stop-fixes.json` and will run before implementation.

---

## ✅ stop_001: LAZY_LOADING
**Description:** Lazy @OneToMany storePrices in Fruit.java defaults to LAZY with no OSIV in Quarkus. Accessing outside transaction causes LazyInitializationException. Human must decide fetch strategy.
**Fix steps generated:** 1

## ✅ stop_003: TRANSACTION_PROPAGATION
**Description:** Spring @Transactional with propagation=SUPPORTS and readOnly=true not directly supported in Quarkus. Human must decide on alternative approach.
**Fix steps generated:** 5

## ✅ stop_004: TRANSACTION_PROPAGATION
**Description:** Spring @Transactional with propagation=SUPPORTS and readOnly=true on service methods. Human must decide approach for read-only transaction semantics in Quarkus.
**Fix steps generated:** 5

## ✅ stop_005: L2_CACHE
**Description:** Complex programmatic L2 cache setup with HibernatePropertiesCustomizer and JCache/Caffeine CacheManager bean. Quarkus configures L2 cache entirely differently. Requires human redesign of cache topology.
**Fix steps generated:** 4

## ✅ stop_006: L2_CACHE
**Description:** Hibernate L2 cache enabled with JCache region factory. Human must map cached entities (Store with @Cacheable, StoreFruitPrice.store with @Cache NONSTRICT_READ_WRITE) to Quarkus cache configuration.
**Fix steps generated:** 4

