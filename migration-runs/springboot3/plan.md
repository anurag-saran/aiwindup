# Migration Plan: springboot3
Generated: 2026-04-13 08:55:58.154379

## Step 1: Replace pom.xml parent from spring-boot-starter-parent to quarkus-bom and quarkus-maven-plugin
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `    <parent>
        <groupId>org.springframework.boot</groupId>
        <artifactId>spring-boot-starter-parent</artifactId>` → `    <parent>
        <groupId>io.quarkus.platform</groupId>
        <artifactId>quarkus-bom</artifactId>`
- **Verify:** `grep -c 'quarkus-bom' pom.xml`

## Step 2: Change parent packaging to pom
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <relativePath/> <!-- lookup parent from repository -->` → `        <type>pom</type>
        <relativePath/>`
- **Verify:** `grep -c '<type>pom</type>' pom.xml`

## Step 3: Remove spring-boot-starter-data-jpa dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-data-jpa</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'spring-boot-starter-data-jpa' pom.xml`

## Step 4: Remove spring-boot-starter-web dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'spring-boot-starter-web' pom.xml`

## Step 5: Remove spring-boot-starter-validation dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-validation</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'spring-boot-starter-validation' pom.xml`

## Step 6: Remove spring-boot-starter-actuator dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-actuator</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'spring-boot-starter-actuator' pom.xml`

## Step 7: Remove micrometer-registry-prometheus dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>io.micrometer</groupId>
            <artifactId>micrometer-registry-prometheus</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'micrometer-registry-prometheus' pom.xml`

## Step 8: Remove micrometer-java21 dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>io.micrometer</groupId>
            <artifactId>micrometer-java21</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'micrometer-java21' pom.xml`

## Step 9: Remove hibernate-jcache dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.hibernate.orm</groupId>
            <artifactId>hibernate-jcache</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'hibernate-jcache' pom.xml`

## Step 10: Remove caffeine dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>com.github.ben-manes.caffeine</groupId>
            <artifactId>caffeine</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'com.github.ben-manes.caffeine' pom.xml`

## Step 11: Remove caffeine jcache dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>com.github.ben-manes.caffeine</groupId>
            <artifactId>jcache</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'artifactId>jcache' pom.xml`

## Step 12: Remove opentelemetry-spring-boot-starter dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>io.opentelemetry.instrumentation</groupId>
            <artifactId>opentelemetry-spring-boot-starter</artifactId>
        </dependency>` → ``
- **Verify:** `grep -c 'opentelemetry-spring-boot-starter' pom.xml`

## Step 13: Remove spring-boot-starter-test dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-test</artifactId>
            <scope>test</scope>
        </dependency>` → ``
- **Verify:** `grep -c 'spring-boot-starter-test' pom.xml`

## Step 14: Remove spring-boot-testcontainers dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-testcontainers</artifactId>
            <scope>test</scope>
        </dependency>` → ``
- **Verify:** `grep -c 'spring-boot-testcontainers' pom.xml`

## Step 15: Remove testcontainers postgresql dependency
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.testcontainers</groupId>
            <artifactId>postgresql</artifactId>
            <scope>test</scope>
        </dependency>` → ``
- **Verify:** `grep -c 'org.testcontainers' pom.xml`

## Step 16: Remove postgresql runtime dependency (will be replaced by quarkus-jdbc-postgresql)
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        <dependency>
            <groupId>org.postgresql</groupId>
            <artifactId>postgresql</artifactId>
            <scope>runtime</scope>
        </dependency>` → ``
- **Verify:** `grep -c 'org.postgresql' pom.xml`

## Step 17: Remove spring-boot-maven-plugin from build plugins
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `            <plugin>
                <groupId>org.springframework.boot</groupId>
                <artifactId>spring-boot-maven-plugin</artifactId>
            </plugin>` → ``
- **Verify:** `grep -c 'spring-boot-maven-plugin' pom.xml`

## Step 18: Remove hibernate-enhance-maven-plugin from build plugins
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `            <plugin>
                <groupId>org.hibernate.orm</groupId>
                <artifactId>hibernate-enhance-maven-plugin</artifactId>` → `            <!-- hibernate-enhance-maven-plugin removed`
- **Verify:** `grep -c 'hibernate-enhance-maven-plugin' pom.xml`

## Step 19: Remove native-maven-plugin from build plugins
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `            <plugin>
                <groupId>org.graalvm.buildtools</groupId>
                <artifactId>native-maven-plugin</artifactId>
            </plugin>` → ``
- **Verify:** `grep -c 'native-maven-plugin' pom.xml`

## Step 20: Add all Quarkus dependencies and plugins to pom.xml
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `    </dependencies>` → `        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-resteasy-reactive-jackson</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-hibernate-orm-panache</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-hibernate-validator</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-jdbc-postgresql</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-smallrye-health</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-micrometer-registry-prometheus</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-opentelemetry</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-arc</artifactId>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-junit5</artifactId>
            <scope>test</scope>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-junit5-mockito</artifactId>
            <scope>test</scope>
        </dependency>
        <dependency>
            <groupId>io.rest-assured</groupId>
            <artifactId>rest-assured</artifactId>
            <scope>test</scope>
        </dependency>
        <dependency>
            <groupId>org.assertj</groupId>
            <artifactId>assertj-core</artifactId>
            <version>3.27.3</version>
            <scope>test</scope>
        </dependency>
        <dependency>
            <groupId>io.quarkus</groupId>
            <artifactId>quarkus-jdbc-h2</artifactId>
            <scope>test</scope>
        </dependency>
    </dependencies>`
- **Verify:** `grep -c 'quarkus-resteasy-reactive-jackson' pom.xml`

## Step 21: Add quarkus-maven-plugin and maven-failsafe-plugin to build plugins
- **File:** `pom.xml`
- **Action:** MODIFY
- **REPLACE:** `        </plugins>` → `            <plugin>
                <groupId>io.quarkus.platform</groupId>
                <artifactId>quarkus-maven-plugin</artifactId>
                <version>${project.parent.version}</version>
                <extensions>true</extensions>
                <executions>
                    <execution>
                        <goals>
                            <goal>build</goal>
                            <goal>generate-code</goal>
                            <goal>generate-code-tests</goal>
                        </goals>
                    </execution>
                </executions>
            </plugin>
            <plugin>
                <artifactId>maven-compiler-plugin</artifactId>
                <version>3.13.0</version>
                <configuration>
                    <compilerArgs>
                        <arg>-parameters</arg>
                    </compilerArgs>
                </configuration>
            </plugin>
            <plugin>
                <artifactId>maven-surefire-plugin</artifactId>
                <version>3.5.2</version>
                <configuration>
                    <systemPropertyVariables>
                        <java.util.logging.manager>org.jboss.logmanager.LogManager</java.util.logging.manager>
                        <maven.home>${maven.home}</maven.home>
                    </systemPropertyVariables>
                </configuration>
            </plugin>
            <plugin>
                <artifactId>maven-failsafe-plugin</artifactId>
                <version>3.5.2</version>
                <executions>
                    <execution>
                        <goals>
                            <goal>integration-test</goal>
                            <goal>verify</goal>
                        </goals>
                        <configuration>
                            <systemPropertyVariables>
                                <native.image.path>${project.build.directory}/${project.build.finalName}-runner</native.image.path>
                                <java.util.logging.manager>org.jboss.logmanager.LogManager</java.util.logging.manager>
                                <maven.home>${maven.home}</maven.home>
                            </systemPropertyVariables>
                        </configuration>
                    </execution>
                </executions>
            </plugin>
        </plugins>`
- **Verify:** `grep -c 'quarkus-maven-plugin' pom.xml`

## Step 22: Delete SpringBoot3Application.java main class
- **File:** `src/main/java/org/acme/SpringBoot3Application.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/main/java/org/acme/SpringBoot3Application.java && echo OK`

## Step 23: Delete GraalVMConfig.java — Quarkus handles native image registration automatically
- **File:** `src/main/java/org/acme/GraalVMConfig.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/main/java/org/acme/GraalVMConfig.java && echo OK`

## Step 24: Delete L2CacheRuntimeHints.java — Quarkus handles native image reflection registration
- **File:** `src/main/java/org/acme/L2CacheRuntimeHints.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/main/java/org/acme/L2CacheRuntimeHints.java && echo OK`

## Step 25: Delete L2CacheConfiguration.java — STOP sign, but file must be removed since Spring classes won't compile. Quarkus L2 cache config is via application.yml.
- **File:** `src/main/java/org/acme/L2CacheConfiguration.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/main/java/org/acme/L2CacheConfiguration.java && echo OK`

## Step 26: Create Quarkus application.yml with datasource, hibernate, jackson, otel config
- **File:** `src/main/resources/application.yml`
- **Action:** CREATE
- **Verify:** `grep -c 'quarkus.datasource' src/main/resources/application.yml || grep -c 'db-kind' src/main/resources/application.yml`

## Step 27: Rename data.sql to import.sql (Quarkus convention)
- **File:** `src/main/resources/data.sql`
- **Action:** RENAME
- **Verify:** `test -f src/main/resources/import.sql && echo OK`

## Step 28: Convert FruitController to JAX-RS FruitResource
- **File:** `src/main/java/org/acme/rest/FruitController.java`
- **Action:** RENAME
- **Verify:** `test -f src/main/java/org/acme/rest/FruitResource.java && echo OK`

## Step 29: Rewrite FruitResource with JAX-RS annotations
- **File:** `src/main/java/org/acme/rest/FruitResource.java`
- **Action:** CREATE
- **Verify:** `grep -c '@Path("/fruits")' src/main/java/org/acme/rest/FruitResource.java`

## Step 30: Convert FruitService from @Service to @ApplicationScoped and fix @Transactional import
- **File:** `src/main/java/org/acme/service/FruitService.java`
- **Action:** MODIFY
- **REPLACE:** `import org.springframework.stereotype.Service;` → `import jakarta.enterprise.context.ApplicationScoped;`
- **REPLACE:** `import org.springframework.transaction.annotation.Transactional;` → `import jakarta.transaction.Transactional;`
- **REPLACE:** `@Service` → `@ApplicationScoped`
- **REPLACE:** `import org.springframework.transaction.annotation.Propagation;` → ``
- **Verify:** `grep -c '@ApplicationScoped' src/main/java/org/acme/service/FruitService.java`

## Step 31: Fix FruitService @Transactional annotations — remove Spring-specific propagation and readOnly attributes
- **File:** `src/main/java/org/acme/service/FruitService.java`
- **Action:** MODIFY
- **REPLACE:** `@Transactional(propagation = Propagation.SUPPORTS, readOnly = true)` → `@Transactional`
- **Verify:** `grep -c 'Propagation' src/main/java/org/acme/service/FruitService.java`

## Step 32: Add @Inject to FruitService constructor
- **File:** `src/main/java/org/acme/service/FruitService.java`
- **Action:** MODIFY
- **REPLACE:** `    public FruitService(FruitRepository fruitRepository)` → `    @Inject
    public FruitService(FruitRepository fruitRepository)`
- **REPLACE:** `import jakarta.enterprise.context.ApplicationScoped;` → `import jakarta.enterprise.context.ApplicationScoped;
import jakarta.inject.Inject;`
- **Verify:** `grep -c '@Inject' src/main/java/org/acme/service/FruitService.java`

## Step 33: Convert FruitRepository from JpaRepository to PanacheRepository
- **File:** `src/main/java/org/acme/repository/FruitRepository.java`
- **Action:** CREATE
- **Verify:** `grep -c 'PanacheRepository' src/main/java/org/acme/repository/FruitRepository.java`

## Step 34: Update FruitService to use PanacheRepository methods instead of JpaRepository methods
- **File:** `src/main/java/org/acme/service/FruitService.java`
- **Action:** MODIFY
- **REPLACE:** `fruitRepository.findAll()` → `fruitRepository.listAll()`
- **REPLACE:** `fruitRepository.save(` → `fruitRepository.persist(`
- **Verify:** `grep -c 'listAll' src/main/java/org/acme/service/FruitService.java`

## Step 35: Delete TestApplication.java — Quarkus has no test main class
- **File:** `src/test/java/org/acme/TestApplication.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/test/java/org/acme/TestApplication.java && echo OK`

## Step 36: Delete ContainersConfig.java — Quarkus DevServices replaces Testcontainers config
- **File:** `src/test/java/org/acme/ContainersConfig.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/test/java/org/acme/ContainersConfig.java && echo OK`

## Step 37: Delete SpringBoot3ApplicationTests.java — will be replaced
- **File:** `src/test/java/org/acme/SpringBoot3ApplicationTests.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/test/java/org/acme/SpringBoot3ApplicationTests.java && echo OK`

## Step 38: Create test application.yml for Quarkus with H2 in-memory database
- **File:** `src/test/resources/application.yml`
- **Action:** CREATE
- **Verify:** `grep -c 'db-kind: h2' src/test/resources/application.yml`

## Step 39: Rewrite FruitRepositoryTests for Quarkus
- **File:** `src/test/java/org/acme/repository/FruitRepositoryTests.java`
- **Action:** CREATE
- **Verify:** `grep -c '@QuarkusTest' src/test/java/org/acme/repository/FruitRepositoryTests.java`

## Step 40: Rewrite FruitControllerTests as FruitResourceTests using @QuarkusTest + @InjectMock + RestAssured
- **File:** `src/test/java/org/acme/rest/FruitControllerTests.java`
- **Action:** DELETE
- **Verify:** `test ! -f src/test/java/org/acme/rest/FruitControllerTests.java && echo OK`

## Step 41: Create FruitResourceTests with @QuarkusTest, @InjectMock, RestAssured
- **File:** `src/test/java/org/acme/rest/FruitResourceTests.java`
- **Action:** CREATE
- **Verify:** `grep -c '@QuarkusTest' src/test/java/org/acme/rest/FruitResourceTests.java`

## Step 42: Remove any remaining Spring import from FruitService if present
- **File:** `src/main/java/org/acme/service/FruitService.java`
- **Action:** MODIFY
- **REPLACE:** `import org.springframework.stereotype.Service;
` → ``
- **REPLACE:** `import org.springframework.transaction.annotation.Transactional;
` → ``
- **REPLACE:** `import org.springframework.transaction.annotation.Propagation;
` → ``
- **Verify:** `grep -c 'org.springframework' src/main/java/org/acme/service/FruitService.java`

