package org.acme.repository;

import io.quarkus.test.junit.QuarkusTest;
import jakarta.inject.Inject;
import jakarta.transaction.Transactional;
import org.acme.domain.Fruit;
import org.junit.jupiter.api.Test;

import java.util.Optional;

import static org.assertj.core.api.Assertions.assertThat;

@QuarkusTest
public class FruitRepositoryTests {

    @Inject
    FruitRepository fruitRepository;

    @Test
    @Transactional
    public void testPersistAndFindByName() {
        Fruit fruit = new Fruit();
        fruit.setName("TestApple");
        fruitRepository.persist(fruit);

        Optional<Fruit> found = fruitRepository.findByName("TestApple");
        assertThat(found).isPresent();
        assertThat(found.get().getName()).isEqualTo("TestApple");
    }

    @Test
    @Transactional
    public void testListAll() {
        Fruit fruit1 = new Fruit();
        fruit1.setName("TestBanana_" + System.nanoTime());
        fruitRepository.persist(fruit1);

        Fruit fruit2 = new Fruit();
        fruit2.setName("TestCherry_" + System.nanoTime());
        fruitRepository.persist(fruit2);

        assertThat(fruitRepository.listAll()).hasSizeGreaterThanOrEqualTo(2);
    }
}
