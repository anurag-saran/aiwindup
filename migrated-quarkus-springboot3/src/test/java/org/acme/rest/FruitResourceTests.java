package org.acme.rest;

import io.quarkus.test.junit.QuarkusTest;
import io.quarkus.test.InjectMock;
import org.acme.dto.FruitDTO;
import org.acme.service.FruitService;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;

import java.util.Collections;
import java.util.List;
import java.util.Optional;

import static io.restassured.RestAssured.given;
import static org.hamcrest.Matchers.*;

@QuarkusTest
public class FruitResourceTests {

    @InjectMock
    FruitService fruitService;

    @Test
    public void testGetAll() {
        FruitDTO dto = new FruitDTO(null, "Apple", null, Collections.emptyList());
        Mockito.when(fruitService.getAllFruits()).thenReturn(List.of(dto));

        given()
            .when().get("/fruits")
            .then()
                .statusCode(200)
                .body("$.size()", is(1))
                .body("[0].name", equalTo("Apple"));

        Mockito.verify(fruitService).getAllFruits();
    }

    @Test
    public void testGetFruitByName() {
        FruitDTO dto = new FruitDTO(null, "Apple", null, Collections.emptyList());
        Mockito.when(fruitService.getFruitByName("Apple")).thenReturn(Optional.of(dto));

        given()
            .when().get("/fruits/Apple")
            .then()
                .statusCode(200)
                .body("name", equalTo("Apple"));

        Mockito.verify(fruitService).getFruitByName("Apple");
    }

    @Test
    public void testGetFruitByNameNotFound() {
        Mockito.when(fruitService.getFruitByName("Unknown")).thenReturn(Optional.empty());

        given()
            .when().get("/fruits/Unknown")
            .then()
                .statusCode(404);

        Mockito.verify(fruitService).getFruitByName("Unknown");
    }

    @Test
    public void testAddFruit() {
        FruitDTO input = new FruitDTO(null, "Mango", null, Collections.emptyList());
        FruitDTO output = new FruitDTO(null, "Mango", null, Collections.emptyList());
        Mockito.when(fruitService.createFruit(Mockito.any(FruitDTO.class))).thenReturn(output);

        given()
            .contentType("application/json")
            .body("{\"name\":\"Mango\"}")
            .when().post("/fruits")
            .then()
                .statusCode(200)
                .body("name", equalTo("Mango"));

        Mockito.verify(fruitService).createFruit(Mockito.any(FruitDTO.class));
    }
}
