input = [3,3,3,3,0,0,5,4,3]


found = []
dupe = []
for i in input:
    if i in found:
        if not i in dupe:
            dupe.append(i)
    else:
        found.append(i)

print(f"dupes={dupe}")




input = [1, 2, 3, 4]

l = len(input)
for idx, num in enumerate(input):
    prod = 0
    curr = input[idx]
    for idx2, num2 in enumerate(input):
        if idx2 == idx:
            continue
        else:
            if prod == 0:
                prod = input[idx2]
            else:
                prod *= input[idx2]
    print(f"product={prod}")


"""
Write a Program To REVERSE content of the given String by using slice operator.
Write a Program To REVERSE content of the given String by using reversed() function.
Write a Program To REVERSE content of the given String by using while loop.
Write a Program To REVERSE order of words present in the given string.
"""

s = "abcdefghijklmnop"
r_s = s[::-1]
print(r_s)

r_s2 = reversed(s)
print(list(r_s2))




def reverse_str(s):
    l = len(s)
    pos = l
    rs = ""
    while pos>0:
        rs = rs + s[pos-1]
        pos -= 1
    return rs

print(f"While reversed {reverse_str(s)}")

word_string = "good good morning everyone how are you?"

s_ws = word_string.split()
print([w for w in s_ws])
print([w for w in reversed(s_ws)])

# remove duplicate words from string
print(f"Removed dupe words {set(s_ws)}")


# titles

str = "Hilton hotel"
str_t = "These Are Titled"
print(f"titled?{str.istitle()=} {str_t.istitle()=}")


print( 'plane' in 'The worlds fastest plane' ) #=> True


s = "the worlds fasted plan is this"
print(s.find("worlds"), s.find("nope"))
# print(s.index("worlds"), s.index("nope"))

wc = len(word_string.split())
print(f"word count {wc}")

print(f"count o's {word_string.count('o')}")

print(f"capitalised {word_string.capitalize()}")

word_string = "the good good morning the everyone how are you?"
print(f"index position of morning {word_string.index('morning')}")
print(f"index position of morning with start end {word_string.index('the', 4, 55)}")

print("This is a format str {} was {}!".format("first", "second"))
print(word_string.isnumeric())
numeric_str = "32482848"
print(numeric_str.isnumeric())
print(word_string.split('how'))
print(f'split seps {"how--are--you".split("--")}')

print("dwdwD".islower())

print('.'.join(reversed(word_string)))

l = ["first","second","third"]
l_s = "first second third"
print('-'.join(reversed(l)))
print(''.join(reversed(l_s)))


s = "abracadabra"
n_s = s[0].upper()+s[1:-1] + s[-1].upper()
print(n_s)

sentence = "It was a stormy night\nThe house creeked\nThe wind blew."
print('___'.join(sentence.splitlines()))


string = 'I like to eat apples'
print(string[:6])
print(string[7:9])
print(string[0:-1:2])

s = "onee9"
print(f"isaplha {s[0:2].isalpha()}")


print(f'replaced {word_string.replace("how", "bugger")}')

print(f'min={min("strings")}')

s = "Ten10_"
print (s.isalnum())

string = '  string of whitespace    '

print(string.strip())
print(sentence.endswith('It'))

print("dehdhe hfdhweh hwehd we".title())
print("dehdhe hfdhweh hwehd we".capitalize())


sentence = "If you want to be a ninja"
print(sentence.partition(' to '))


# create mapping
mapping = str.maketrans("abcs", "123S")
print("abcs abcs translated".translate(mapping))

s = "hello workd 1 and 12"
vowels = ['a', 'e', 'i', 'o', 'u']
print(''.join([c for c in s if c not in vowels]))



s = "the a worlds"
print(s.find("worlds"), s.find("nope"))
print(s.rfind('a'))