def generator(max):
    n1, n2 = 0,1
    count = 0
    while count<max:
        yield n1
        nth = n1 + n2
        n1 = n2
        n2 = nth
        count +=1


for i in generator(20):
    print(i)
import itertools

l = [10,23,2,32,32,4,23,3]


def averager(iterable):
    total_sum = 0
    total_elements = 0
    average = []
    for number in iterable:
        total_sum += number
        total_elements += 1
        average.append(round(total_sum/total_elements,2))
    return average

def generator_averager(iterable):
    total_sum = 0
    total_elements = 0
    for number in iterable:
        total_sum += number
        total_elements += 1
        yield round(total_sum/total_elements,2)

print(averager(l))

print(list(generator_averager(l)))

for i in itertools.accumulate([2,3,4,5,6], lambda a,b: a*b):
    print(f"=>{i}")

GFG = [5, 3, 6, 20, 1, 9, 1]

# using the itertools.accumulate()

# Now here no need to import operator
# as we are not using any operator
# Try after removing it gives same result
result = itertools.accumulate(GFG, max)

# printing each item from list
for each in result:
    print(each)


def coroutine(a):
    print(f"--> Started with {a}")
    b = yield
    print(f"But continues with {b}")


mycoro = coroutine(2)
next(mycoro)
mycoro.send(5)
