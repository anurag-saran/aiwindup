package org.acme.repository;

import jakarta.enterprise.context.ApplicationScoped;
import io.quarkus.hibernate.orm.panache.PanacheRepository;
import org.acme.domain.Fruit;

import java.util.Optional;

@ApplicationScoped
public class FruitRepository implements PanacheRepository<Fruit> {

    public Optional<Fruit> findByName(String name) {
        return find("name", name).firstResultOptional();
    }
}
