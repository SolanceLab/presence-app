# `make get` fetches the four rooms at the releases this set was checked with; `make test` checks the set itself.
SCRIPTORIUM = v2.1.0
SCRIPTORIUM_SHA = 388e08de7632602e50c03c8a902cc2c88cc94428
ANTECHAMBER = v1.5.0
ANTECHAMBER_SHA = e4098690a1f0a42c55ec1f96b1b0ac1ba779c1d8
VAULT_MAP   = v1.4.2
VAULT_MAP_SHA   = 2167c016c911b199df95acc66faee9636eb641ea
WORK_MAP    = v0.5.2
WORK_MAP_SHA    = 57aa758e2c8b93c7b3f60050caf5f83713c749d2

.PHONY: get test bump bump-check bundle
get:
	@mkdir -p rooms
	@for pair in scriptorium:$(SCRIPTORIUM) antechamber:$(ANTECHAMBER) vault-map:$(VAULT_MAP) work-map:$(WORK_MAP); do \
	  room=$${pair%%:*}; tag=$${pair#*:}; \
	  if [ ! -d rooms/$$room ]; then \
	    git -c advice.detachedHead=false clone -q --depth 1 --branch $$tag https://github.com/SolanceLab/$$room.git rooms/$$room || exit 1; \
	  fi; \
	  have=$$(git -C rooms/$$room describe --tags --exact-match 2>/dev/null); \
	  if [ "$$have" != "$$tag" ]; then \
	    echo "rooms/$$room is at '$${have:-no tag}', not $$tag: delete rooms/$$room and run make get again"; exit 1; \
	  fi; \
	  echo "rooms/$$room at $$tag"; \
	done

test:
	python3 -m unittest discover -s tests -q
bump:
	python3 scripts/bump.py
bump-check:
	python3 scripts/bump.py --check

# `make bundle` (after `make get`) refreshes the Codex plugin from the pinned rooms: their skills, and the exact Antechamber commit.
bundle:
	python3 scripts/bundle.py
