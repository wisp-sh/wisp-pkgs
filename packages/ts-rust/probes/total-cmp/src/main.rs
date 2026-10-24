fn main() { assert_eq!(1f64.total_cmp(&2f64), std::cmp::Ordering::Less); assert!(f64::NAN.total_cmp(&f64::INFINITY).is_gt()); println!("42"); }
