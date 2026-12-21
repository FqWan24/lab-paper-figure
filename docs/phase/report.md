# Phase correction before selective sensor fusion

Technical note. Two-column paper. The opening figure occupies one 216 pt column. The method figure spans both columns (450 pt). The manuscript language is English.

## Motivation

Each station reports one cycle of an integer-valued signal. Two sensors sample the same eight phases, but one clock may be shifted by several bins. Averaging the readings at equal indices can smear a peak. A local outlier may also remain after correcting the clock offset. Neither sensor is designated as ground truth.

## Method

1. Let A be the station with a known clock and B the second station. For each candidate shift k in {0,...,7}, define B'(i,k)=B[(i+k) mod 8], with indices starting at 0. Minimize the circular absolute mismatch E(k) = sum_i |A[i]−B'(i,k)| over the cycle, resolving ties by choosing the smallest k. Use this one shared shift k* for all bins. The last and first bins are adjacent.

2. After alignment, test |A[i]−B'(i,k*)| ≤ δ in each bin. Emit the arithmetic mean in accepted bins. When the devices still disagree, emit an explicitly missing value and keep the original aligned pair for later inspection. Do not interpolate, impute zero, or decide which sensor is wrong.

## Worked example

A = [0,1,5,2,0,0,2,1], B = [2,1,0,1,5,3,0,4], δ = 1. These numbers illustrate the computation only. We have no benchmark claims.
