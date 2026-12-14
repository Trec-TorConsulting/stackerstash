# Spec Delta

## ADDED Requirements

### Requirement: Circulating coin in a 2x2 is that coin
Identification of a circulating US coin in a 2x2 SHALL return that coin as category `COIN`, with its year, denomination, and series. It SHALL NOT apply bullion fineness or troy weight from the flip. Notes SHALL record the 2x2 holder.

#### Scenario: 1979 Lincoln cent is not a dollar and not bullion
- **WHEN** identify runs on the front and back of a 1979 Lincoln Memorial cent in a 2x2
- **THEN** the candidate year is 1979, the denomination is 1 cent, the series is Lincoln Memorial Cent, the category is `COIN`, the metal is not gold or silver, and the title is not a Susan B. Anthony dollar or a bullion round

#### Scenario: Obscured ONE CENT does not become silver
- **WHEN** 1979 and a Lincoln or Memorial design are visible, `ONE CENT` is glare-obscured, and a model or OCR pass returns silver or a dollar
- **THEN** the normalized candidate stays a Lincoln cent and does not keep a precious-metal weight or fineness

#### Scenario: Unreadable mint mark is not invented
- **WHEN** a 1979 cent shows no legible mint mark
- **THEN** the candidate does not invent an S proof or a Type 1 versus Type 2 variety

#### Scenario: Bullion in a flip still reads the holder
- **WHEN** the piece is a round or bar in a 2x2 and the flip or stamp shows fineness and weight with no circulating denomination
- **THEN** metal, weight, and purity from those notations are kept

#### Scenario: Holder note does not replace the title
- **WHEN** a circulating coin in a 2x2 is identified
- **THEN** notes record that the coin is housed in a 2x2 and the title remains the coin
