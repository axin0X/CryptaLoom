project('graph-fixture', 'c')
openssl = dependency('openssl', required: true)
gmssl = dependency('gmssl', required: false)
executable('app', 'src/hash.c', dependencies: [openssl, gmssl])
