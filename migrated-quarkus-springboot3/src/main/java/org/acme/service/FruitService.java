package org.acme.service;

import java.util.List;
import java.util.Optional;

import org.acme.domain.Fruit;
import org.acme.dto.FruitDTO;
import org.acme.mapping.FruitMapper;
import org.acme.repository.FruitRepository;

import jakarta.enterprise.context.ApplicationScoped;
import jakarta.inject.Inject;
import jakarta.transaction.Transactional;

import io.opentelemetry.instrumentation.annotations.SpanAttribute;
import io.opentelemetry.instrumentation.annotations.WithSpan;

@ApplicationScoped
public class FruitService {

  @Inject
  FruitRepository fruitRepository;

  @WithSpan("FruitService.getAllFruits")
  @Transactional(Transactional.TxType.SUPPORTS)
  public List<FruitDTO> getAllFruits() {
    return fruitRepository.listAll().stream()
        .map(fruit -> FruitMapper.map((Fruit) fruit))
        .toList();
  }

  @WithSpan("FruitService.getFruitByName")
  @Transactional(Transactional.TxType.SUPPORTS)
  public Optional<FruitDTO> getFruitByName(@SpanAttribute("arg.name") String name) {
    return fruitRepository.findByName(name)
        .map(FruitMapper::map);
  }

  @WithSpan("FruitService.createFruit")
  @Transactional
  public FruitDTO createFruit(@SpanAttribute("arg.fruit") FruitDTO fruitDTO) {
    Fruit fruit = FruitMapper.map(fruitDTO);
    fruitRepository.persist(fruit);
    return FruitMapper.map(fruit);
  }
}
