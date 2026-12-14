# Banco de descriptores — plantillas por materia y tipo cognitivo.

NO es una rúbrica y no califica nada. Es el punto de partida del borrador que
'generar-rubrica' le propone al docente, para que pase de redactar cinco
descriptores observables desde cero a corregir cinco que ya tienen forma.

Los {huecos} entre llaves los completa el docente con el contenido de SU
pregunta. Una plantilla con un hueco sin rellenar es un error del borrador:
'preparar-rubrica.py' se niega a volcarla al .yaml.

Si una materia no tiene plantillas para una categoría, se usan las de
'general'. Agregar una materia es agregar una clave acá: nada más la lee.

Toda plantilla, con los huecos quitados, tiene que pasar el chequeo de
descriptores de validar-rubrica.py. Hay una prueba que lo verifica.

## general · desarrollo

eje: el concepto central y la relación que la pregunta exige

nivel: logrado · Nombra {el concepto central} y lo relaciona con {la relación exigida}, con al menos un ejemplo o dato propio.
nivel: casi_logrado · Nombra {el concepto central} y lo relaciona con {la relación exigida}, sin ejemplo ni dato que lo respalde.
nivel: parcial · Nombra {el concepto central} pero no establece la relación con {la relación exigida}.
nivel: incipiente · Menciona {un término del tema} como palabra suelta, sin desarrollar ninguna idea.
nivel: no_logrado · No menciona {el concepto central} en ninguna parte de la respuesta.

## general · razonamiento_critico

eje: posición, razón que la sostiene y objeción

nivel: logrado · Toma una posición sobre {la cuestión} y la sostiene con {la razón exigida}, considerando al menos una objeción.
nivel: casi_logrado · Toma una posición sobre {la cuestión} y la sostiene con {la razón exigida}, sin considerar ninguna objeción.
nivel: parcial · Toma una posición sobre {la cuestión} pero la razón que da no se apoya en {la razón exigida}.
nivel: incipiente · Repite el enunciado o describe {el tema} sin tomar ninguna posición.
nivel: no_logrado · Afirma lo contrario de {la razón exigida} o no responde la pregunta.

## general · razonamiento_matematico

eje: el procedimiento y el resultado son dos cosas distintas

nivel: logrado · Plantea {el planteo esperado}, ejecuta el procedimiento completo y llega a {el resultado}, con los pasos escritos.
nivel: casi_logrado · Plantea {el planteo esperado} y llega a {el resultado} con un error de cálculo aislado que no cambia el método.
nivel: parcial · Plantea {el planteo esperado} pero no completa el procedimiento ni llega a {el resultado}.
nivel: incipiente · Escribe datos o fórmulas del enunciado sin plantear {el planteo esperado}.
nivel: no_logrado · Da un resultado sin ningún procedimiento visible, o plantea una operación que no corresponde.

## matematica · desarrollo

eje: enunciar la propiedad y justificar por qué se aplica

nivel: logrado · Enuncia {la propiedad} y justifica por qué se aplica a {el caso}, con un contraejemplo o caso límite.
nivel: casi_logrado · Enuncia {la propiedad} y justifica por qué se aplica a {el caso}, sin considerar casos límite.
nivel: parcial · Enuncia {la propiedad} sin justificar por qué se aplica a {el caso}.
nivel: incipiente · Nombra {la propiedad} por su nombre sin enunciar qué afirma.
nivel: no_logrado · No nombra {la propiedad} ni ninguna otra que se aplique a {el caso}.

## matematica · razonamiento_matematico

eje: traducción del enunciado, operación y control del resultado

nivel: logrado · Traduce el enunciado a {la expresión o ecuación}, opera hasta {el resultado} y controla que la unidad corresponda.
nivel: casi_logrado · Traduce el enunciado a {la expresión o ecuación} y opera hasta {el resultado}, sin controlar unidades ni sentido.
nivel: parcial · Traduce el enunciado a {la expresión o ecuación} pero se detiene antes de despejar {la incógnita}.
nivel: incipiente · Copia los datos del enunciado sin escribir ninguna expresión que los relacione.
nivel: no_logrado · Escribe un número final sin operación visible, o aplica una fórmula ajena al problema.

## lengua · desarrollo

eje: tesis, evidencia textual y cohesión

nivel: logrado · Formula {la tesis} y la sostiene con al menos dos pasajes del texto, enlazados con conectores.
nivel: casi_logrado · Formula {la tesis} y la sostiene con un solo pasaje del texto.
nivel: parcial · Formula {la tesis} pero no la apoya en ningún pasaje del texto.
nivel: incipiente · Resume lo que dice el texto sin formular ninguna tesis propia.
nivel: no_logrado · No formula {la tesis} ni menciona el texto que debía analizar.

## lengua · razonamiento_critico

eje: lo que el texto afirma frente a lo que da por supuesto

nivel: logrado · Distingue lo que el texto afirma de lo que {el autor} da por supuesto, y nombra el efecto buscado en el lector.
nivel: casi_logrado · Distingue lo que el texto afirma de lo que {el autor} da por supuesto, sin nombrar el efecto en el lector.
nivel: parcial · Nombra un supuesto de {el autor} sin distinguirlo de lo que el texto afirma.
nivel: incipiente · Opina sobre el texto sin señalar ninguna afirmación ni ningún supuesto concreto.
nivel: no_logrado · Atribuye al texto lo contrario de lo que dice, o no lo menciona.

## historia · desarrollo

eje: causa, fuente y cronología

nivel: logrado · Ubica {el hecho} en su período, nombra al menos dos causas y las distingue de sus consecuencias.
nivel: casi_logrado · Ubica {el hecho} en su período y nombra una sola causa, sin distinguirla de las consecuencias.
nivel: parcial · Nombra {el hecho} sin ubicarlo en su período ni dar ninguna causa.
nivel: incipiente · Menciona nombres o fechas sueltas sin relacionarlos con {el hecho}.
nivel: no_logrado · Ubica {el hecho} en un período equivocado o no lo menciona.

## historia · razonamiento_critico

eje: contraste de fuentes y los intereses de cada una

nivel: logrado · Contrasta {las dos posiciones o fuentes} y explica de qué intereses proviene cada una.
nivel: casi_logrado · Contrasta {las dos posiciones o fuentes} sin explicar de qué intereses provienen.
nivel: parcial · Describe una sola de {las dos posiciones o fuentes} sin contrastarla con la otra.
nivel: incipiente · Nombra las fuentes sin decir qué sostiene ninguna de las dos.
nivel: no_logrado · Presenta una interpretación como el único hecho posible, sin ningún contraste.

## ciencias_naturales · desarrollo

eje: el proceso, dónde ocurre, qué entra y qué sale

nivel: logrado · Nombra {el proceso}, dice dónde ocurre y relaciona sus insumos con sus productos.
nivel: casi_logrado · Nombra {el proceso} y dice dónde ocurre, sin relacionar los insumos con los productos.
nivel: parcial · Nombra {el proceso} sin decir dónde ocurre ni qué entra o sale de él.
nivel: incipiente · Menciona {un término del tema} sin describir ningún proceso ni nombrar dónde ocurre.
nivel: no_logrado · No nombra {el proceso} ni ninguno de sus componentes.

## ciencias_naturales · razonamiento_critico

eje: explicación del fenómeno y cómo se la pone a prueba

nivel: logrado · Formula una explicación de {el fenómeno} y dice qué observación la confirmaría o la refutaría.
nivel: casi_logrado · Formula una explicación de {el fenómeno} sin decir cómo se la podría poner a prueba.
nivel: parcial · Describe {el fenómeno} sin formular ninguna explicación de por qué ocurre.
nivel: incipiente · Repite el enunciado con otras palabras, sin describir ni explicar nada.
nivel: no_logrado · Da una explicación que contradice {el principio en juego}, o no responde.

## filosofia · desarrollo

eje: reconstruir la tesis del autor y el argumento que la sostiene

nivel: logrado · Reconstruye la tesis de {el autor} con sus propias palabras y nombra el argumento que la sostiene.
nivel: casi_logrado · Reconstruye la tesis de {el autor} sin nombrar el argumento que la sostiene.
nivel: parcial · Menciona el tema que trata {el autor} sin reconstruir ninguna tesis.
nivel: incipiente · Nombra a {el autor} o el concepto sin decir qué sostiene.
nivel: no_logrado · Atribuye a {el autor} una tesis que no es la suya, o no lo menciona.

## filosofia · razonamiento_critico

eje: objeción a la tesis y respuesta posible

nivel: logrado · Formula una objeción a {la tesis} y anticipa cómo respondería quien la sostiene.
nivel: casi_logrado · Formula una objeción a {la tesis} sin anticipar ninguna respuesta posible.
nivel: parcial · Expresa desacuerdo con {la tesis} sin formular una objeción con razones.
nivel: incipiente · Repite {la tesis} sin tomar ninguna posición frente a ella.
nivel: no_logrado · Sustituye {la tesis} por otra distinta y discute esa.
